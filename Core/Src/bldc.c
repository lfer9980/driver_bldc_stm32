/**
 * @file    bldc.c
 * @brief   Driver BLDC de 6 pasos con sensores Hall.
 *
 * Hardware (ver hardware/Esquematico Driver BLDC STM32.pdf):
 *   - 3 gate drivers de medio puente. Se elige en bldc_config.h:
 *     IR2101 (GATE_DRIVER_IR2101 = 1, default):
 *       pin 2 HIN = PWM (TIM1 CH1..3) -> MOSFET alto
 *       pin 3 LIN = GPIO "SD_x"        -> MOSFET bajo
 *       Sin dead time ni bloqueo cruzado internos: el firmware los pone.
 *     IR2104 / IRS2104 (GATE_DRIVER_IR2101 = 0):
 *       pin 2 IN  = PWM -> alterna MOSFET alto / bajo, dead time interno
 *       pin 3 SD̅  = GPIO -> 0 = ambos MOSFET apagados (fase flotando)
 *   - Hall de colector abierto con pull-up a 3.3 V, en EXTI3/4/5.
 *   - Potenciómetro en ADC1_IN1, corriente de bus (shunt + RC) en ADC1_IN2.
 *
 * Estados de una fase:            IR2101                IR2104
 *   PH_HIGH  (corriente entra)     HIN = PWM, LIN = 0    IN = PWM, SD̅ = 1
 *   PH_LOW   (corriente sale)      HIN = 0,   LIN = 1    IN = 0,   SD̅ = 1
 *   PH_FLOAT (desconectada)        HIN = 0,   LIN = 0    SD̅ = 0
 *
 * En cada paso hay una fase alta, una baja y una flotando. La tabla
 * STEP_FWD dice cuál es cuál; HALL_TO_STEP (bldc_config.h) dice en qué
 * paso está el rotor según los Hall.
 */
#include "main.h"
#include "bldc.h"
#include "bldc_config.h"
#include <stdio.h>

/* ================================================================== */
/* Pines. Si en CubeMX pusiste las etiquetas (User Label) de la guía, */
/* main.h ya los define; si no, se usan estos valores.                */
/* ================================================================== */
#ifndef SD_A_Pin
#define SD_A_Pin        GPIO_PIN_10
#define SD_A_GPIO_Port  GPIOB
#endif
#ifndef SD_B_Pin
#define SD_B_Pin        GPIO_PIN_7
#define SD_B_GPIO_Port  GPIOC
#endif
#ifndef SD_C_Pin
#define SD_C_Pin        GPIO_PIN_6
#define SD_C_GPIO_Port  GPIOB
#endif
#ifndef HALL_A_Pin
#define HALL_A_Pin       GPIO_PIN_3
#define HALL_A_GPIO_Port GPIOB
#endif
#ifndef HALL_B_Pin
#define HALL_B_Pin       GPIO_PIN_5
#define HALL_B_GPIO_Port GPIOB
#endif
#ifndef HALL_C_Pin
#define HALL_C_Pin       GPIO_PIN_4
#define HALL_C_GPIO_Port GPIOB
#endif
#ifndef DIR_Pin
#define DIR_Pin          GPIO_PIN_6
#define DIR_GPIO_Port    GPIOA
#endif
#ifndef BRAKE_Pin
#define BRAKE_Pin        GPIO_PIN_7
#define BRAKE_GPIO_Port  GPIOA
#endif
#ifndef B1_Pin
#define B1_Pin           GPIO_PIN_13
#define B1_GPIO_Port     GPIOC
#endif
#ifndef LD2_Pin
#define LD2_Pin          GPIO_PIN_5
#define LD2_GPIO_Port    GPIOA
#endif

/* Handles que genera CubeMX en main.c */
extern TIM_HandleTypeDef  htim1;
extern ADC_HandleTypeDef  hadc1;
extern UART_HandleTypeDef huart2;

/* ================================================================== */
/* Tablas                                                             */
/* ================================================================== */
typedef enum { PH_FLOAT = 0, PH_LOW, PH_HIGH } phase_mode_t;

enum { PH_A = 0, PH_B, PH_C };

static const uint32_t TIM_CH[3] = { TIM_CHANNEL_1, TIM_CHANNEL_2, TIM_CHANNEL_3 };
static GPIO_TypeDef *const SD_PORT[3] = { SD_A_GPIO_Port, SD_B_GPIO_Port, SD_C_GPIO_Port };
static const uint16_t      SD_PIN[3]  = { SD_A_Pin,       SD_B_Pin,       SD_C_Pin       };

/**
 * Vectores de "una fase contra dos" para la prueba de alineación.
 * El rotor se alinea a la mitad de un sector Hall (SPEC §6.2).
 *              A         B         C          ángulo eléctrico
 */
static const phase_mode_t ALIGN_VEC[6][3] = {
    { PH_HIGH, PH_LOW,  PH_LOW  },   /* #1  A+ BC-     0°  */
    { PH_HIGH, PH_HIGH, PH_LOW  },   /* #2  AB+ C-    60°  */
    { PH_LOW,  PH_HIGH, PH_LOW  },   /* #3  B+ AC-   120°  */
    { PH_LOW,  PH_HIGH, PH_HIGH },   /* #4  BC+ A-   180°  */
    { PH_LOW,  PH_LOW,  PH_HIGH },   /* #5  C+ AB-   240°  */
    { PH_HIGH, PH_LOW,  PH_HIGH },   /* #6  CA+ B-   300°  */
};
static const char *const ALIGN_NAME[6] = {
    "A+ BC-", "AB+ C-", "B+ AC-", "BC+ A-", "C+ AB-", "CA+ B-"
};

/**
 * Paso de conmutación para sentido +: el vector de dos fases que va
 * 90° eléctricos adelante del rotor (máximo par).
 * Índice = vector de alineación k donde se leyó el Hall actual.
 * Sentido -: STEP_FWD[(k + 3) % 6]  (el mismo vector girado 180°).
 *              A          B          C
 */
static const phase_mode_t STEP_FWD[6][3] = {
    { PH_FLOAT, PH_HIGH,  PH_LOW   },   /* k0 -> B+ C-   90° */
    { PH_LOW,   PH_HIGH,  PH_FLOAT },   /* k1 -> B+ A-  150° */
    { PH_LOW,   PH_FLOAT, PH_HIGH  },   /* k2 -> C+ A-  210° */
    { PH_FLOAT, PH_LOW,   PH_HIGH  },   /* k3 -> C+ B-  270° */
    { PH_HIGH,  PH_LOW,   PH_FLOAT },   /* k4 -> A+ B-  330° */
    { PH_HIGH,  PH_FLOAT, PH_LOW   },   /* k5 -> A+ C-   30° */
};

static const phase_mode_t ALL_FLOAT[3] = { PH_FLOAT, PH_FLOAT, PH_FLOAT };
static const phase_mode_t ALL_LOW[3]   = { PH_LOW,   PH_LOW,   PH_LOW   };

static const char *const FAULT_NAME[] = {
    "NINGUNA", "HALL (000/111)", "TABLA (codigo sin entrada en HALL_TO_STEP)",
    "BLOQUEO", "SOBRECORRIENTE"
};

/* ================================================================== */
/* Estado                                                             */
/* ================================================================== */
static volatile bldc_state_t s_state = BLDC_IDLE;
static volatile bldc_fault_t s_fault = BLDC_FAULT_NONE;
static volatile uint32_t     s_last_hall_ms;   /* último cambio de Hall      */
static volatile uint16_t     s_duty_pm;        /* duty aplicado (con rampa)  */
static volatile uint8_t      s_dir_fwd = 1;    /* sentido fijado al arrancar */

static uint32_t s_arr_plus1;                   /* ARR + 1 de TIM1            */
static volatile uint16_t s_adc[2];             /* [0] pot, [1] corriente     */

/* Antirrebote de una entrada activa en bajo */
typedef struct {
    GPIO_TypeDef *port;
    uint16_t      pin;
    uint8_t       stable;   /* 1 = presionado / cerrado */
    uint8_t       count;
    uint8_t       pressed_event;
} input_t;

static input_t s_b1    = { B1_GPIO_Port,    B1_Pin,    0, 0, 0 };
static input_t s_brake = { BRAKE_GPIO_Port, BRAKE_Pin, 0, 0, 0 };
static input_t s_dir   = { DIR_GPIO_Port,   DIR_Pin,   0, 0, 0 };

/* ================================================================== */
/* Utilidades                                                         */
/* ================================================================== */
static inline uint32_t pm_to_ccr(uint32_t pm)
{
    return (pm * s_arr_plus1) / 1000u;
}

static inline uint8_t read_hall(void)
{
    uint8_t a = (HAL_GPIO_ReadPin(HALL_A_GPIO_Port, HALL_A_Pin) == GPIO_PIN_SET);
    uint8_t b = (HAL_GPIO_ReadPin(HALL_B_GPIO_Port, HALL_B_Pin) == GPIO_PIN_SET);
    uint8_t c = (HAL_GPIO_ReadPin(HALL_C_GPIO_Port, HALL_C_Pin) == GPIO_PIN_SET);
    return (uint8_t)((a << 2) | (b << 1) | c);
}

static void print_bits(uint8_t code)
{
    printf("%u%u%u", (code >> 2) & 1u, (code >> 1) & 1u, code & 1u);
}

/** Corriente de bus en mA a partir de la lectura del ADC. */
static inline uint32_t adc_to_ma(uint16_t raw)
{
    /* mV = raw * VREF / FS ;  mA = mV * 1000 / mΩ */
    return ((uint32_t)raw * ADC_VREF_MV * 1000u) / (ADC_FULL_SCALE * SHUNT_MOHM);
}

#if GATE_DRIVER_IR2101
/* Tiempo muerto por software: el IR2101 no lo tiene. ~2-3 µs a 72 MHz. */
static void dead_time_wait(void)
{
    for (volatile uint32_t i = 0; i < DEADTIME_LOOPS; i++) {
        __NOP();
    }
}

/* Qué MOSFET quedó encendido en la última llamada (para no esperar de más). */
static uint8_t s_hi_on[3], s_lo_on[3];

/**
 * Aplica el estado de las 3 fases con IR2101 (HIN/LIN independientes).
 *   1) Apaga primero: MOSFET bajos que dejan de estar en LOW y PWM de las
 *      fases que dejan de estar en HIGH.
 *   2) Si algo se apagó, espera el tiempo muerto.
 *   3) Enciende lo nuevo.
 * Así nunca coinciden HIN = 1 y LIN = 1 en el mismo medio puente.
 * Requiere el preload de CCR deshabilitado (lo hace bldc_init) para que
 * el CCR = 0 surta efecto de inmediato y no hasta el siguiente periodo.
 */
static void bridge_apply(const phase_mode_t m[3], uint32_t ccr)
{
    uint8_t turned_off = 0;
    for (int i = 0; i < 3; i++) {
        if (m[i] != PH_LOW && s_lo_on[i]) {
            HAL_GPIO_WritePin(SD_PORT[i], SD_PIN[i], GPIO_PIN_RESET);
            s_lo_on[i] = 0;
            turned_off = 1;
        }
        if (m[i] != PH_HIGH && s_hi_on[i]) {
            __HAL_TIM_SET_COMPARE(&htim1, TIM_CH[i], 0u);
            s_hi_on[i] = 0;
            turned_off = 1;
        }
    }
    if (turned_off) dead_time_wait();
    for (int i = 0; i < 3; i++) {
        if (m[i] == PH_LOW) {
            HAL_GPIO_WritePin(SD_PORT[i], SD_PIN[i], GPIO_PIN_SET);
            s_lo_on[i] = 1;
        } else if (m[i] == PH_HIGH) {
            __HAL_TIM_SET_COMPARE(&htim1, TIM_CH[i], ccr);
            s_hi_on[i] = (ccr > 0u);
        }
    }
}
#else
/**
 * Aplica el estado de las 3 fases con IR2104 (IN/SD̅).
 * Orden: primero apaga las que flotan, luego fija IN, luego habilita las
 * activas. El dead time lo pone el IR2104.
 */
static void bridge_apply(const phase_mode_t m[3], uint32_t ccr)
{
    for (int i = 0; i < 3; i++) {
        if (m[i] == PH_FLOAT) {
            HAL_GPIO_WritePin(SD_PORT[i], SD_PIN[i], GPIO_PIN_RESET);
        }
    }
    for (int i = 0; i < 3; i++) {
        __HAL_TIM_SET_COMPARE(&htim1, TIM_CH[i], (m[i] == PH_HIGH) ? ccr : 0u);
    }
    for (int i = 0; i < 3; i++) {
        if (m[i] != PH_FLOAT) {
            HAL_GPIO_WritePin(SD_PORT[i], SD_PIN[i], GPIO_PIN_SET);
        }
    }
}
#endif

/** Carga los capacitores de bootstrap: 3 MOSFET bajos encendidos 2 ms.
 *  Con el motor parado no hace nada más (es un freno sin velocidad). */
static void bootstrap_precharge(void)
{
    bridge_apply(ALL_LOW, 0u);
    HAL_Delay(BOOTSTRAP_PRECHARGE_MS);
}

static uint8_t table_is_filled(void)
{
    uint8_t n = 0;
    for (int i = 0; i < 8; i++) {
        if (HALL_TO_STEP[i] >= 0) n++;
    }
    return (n == 6u);
}

/* ================================================================== */
/* Transiciones de estado                                             */
/* ================================================================== */
static void enter_fault(bldc_fault_t why)
{
    bridge_apply(ALL_FLOAT, 0u);
    s_duty_pm = 0;
    s_fault   = why;
    s_state   = BLDC_FAULT;
}

static void enter_idle(void)
{
    bridge_apply(ALL_FLOAT, 0u);
    s_duty_pm = 0;
    s_fault   = BLDC_FAULT_NONE;
    s_state   = BLDC_IDLE;
}

static void enter_brake(void)
{
    s_duty_pm = 0;
    s_state   = BLDC_BRAKE;
    bridge_apply(ALL_LOW, 0u);
}

/**
 * Lee los Hall y aplica el paso que corresponde.
 * Se llama desde la interrupción de los Hall y desde el lazo de 1 ms
 * (con interrupciones deshabilitadas) cuando cambia el duty.
 */
static void commutate(void)
{
    if (s_state != BLDC_RUN) return;

    uint8_t h = read_hall();
    if (h == 0u || h == 7u) {
        enter_fault(BLDC_FAULT_HALL);
        return;
    }
    int8_t k = HALL_TO_STEP[h];
    if (k < 0 || k > 5) {
        enter_fault(BLDC_FAULT_TABLE);
        return;
    }
    uint8_t step = s_dir_fwd ? (uint8_t)k : (uint8_t)((k + 3) % 6);
    bridge_apply(STEP_FWD[step], pm_to_ccr(s_duty_pm));
}

static void enter_run(void)
{
    bootstrap_precharge();
    s_dir_fwd      = s_dir.stable ? 0u : 1u;   /* switch cerrado = sentido - */
    s_duty_pm      = 0;
    s_last_hall_ms = HAL_GetTick();
    s_fault        = BLDC_FAULT_NONE;
    s_state        = BLDC_RUN;
    __disable_irq();
    commutate();
    __enable_irq();
}

/* ================================================================== */
/* Interrupciones                                                     */
/* ================================================================== */
void HAL_GPIO_EXTI_Callback(uint16_t GPIO_Pin)
{
    if (GPIO_Pin == HALL_A_Pin || GPIO_Pin == HALL_B_Pin || GPIO_Pin == HALL_C_Pin) {
        s_last_hall_ms = HAL_GetTick();
        commutate();
    }
}

/** printf -> USART2 (VCP del ST-LINK). Lo usa _write() de syscalls.c. */
int __io_putchar(int ch)
{
    uint8_t c = (uint8_t)ch;
    HAL_UART_Transmit(&huart2, &c, 1, 10);
    return ch;
}

/* ================================================================== */
/* Entradas                                                           */
/* ================================================================== */
static void input_update(input_t *in)
{
    uint8_t raw = (HAL_GPIO_ReadPin(in->port, in->pin) == GPIO_PIN_RESET); /* activo en bajo */
    if (raw != in->stable) {
        if (++in->count >= DEBOUNCE_MS) {
            in->stable = raw;
            in->count  = 0;
            if (raw) in->pressed_event = 1;
        }
    } else {
        in->count = 0;
    }
}

static uint8_t take_event(input_t *in)
{
    uint8_t e = in->pressed_event;
    in->pressed_event = 0;
    return e;
}

/** Duty pedido por el potenciómetro, ya escalado a DUTY_MAX_PM. */
static uint16_t pot_target_pm(void)
{
    uint32_t pm = ((uint32_t)s_adc[0] * 1000u) / ADC_FULL_SCALE;
    if (pm < DUTY_DEADBAND_PM) return 0;
    return (uint16_t)((pm * DUTY_MAX_PM) / 1000u);
}

/* ================================================================== */
/* Prueba de alineación (REQ-MIN-14, SPEC §6.2)                       */
/* ================================================================== */
static void alignment_test(void)
{
    uint8_t res[ALIGN_ROUNDS][6];
    uint8_t flicker = 0;

    printf("\r\n=== PRUEBA DE ALINEACION ===\r\n");
    printf("Duty %u.%u %%, %u ms por vector. Suelta FRENO.\r\n",
           (unsigned)(DUTY_TEST_PM / 10u), (unsigned)(DUTY_TEST_PM % 10u),
           (unsigned)ALIGN_STEP_MS);
    HAL_Delay(1500);
    bootstrap_precharge();

    for (uint32_t r = 0; r < ALIGN_ROUNDS; r++) {
        printf("\r\n-- Vuelta %lu --\r\n", (unsigned long)(r + 1u));
        for (int k = 0; k < 6; k++) {
            bridge_apply(ALIGN_VEC[k], pm_to_ccr(DUTY_TEST_PM));
            HAL_Delay(ALIGN_STEP_MS - (ALIGN_SAMPLES * 10u));

            uint8_t first = read_hall();
            uint8_t stable = 1;
            for (uint32_t s = 0; s < ALIGN_SAMPLES; s++) {
                if (read_hall() != first) stable = 0;
                HAL_Delay(10);
            }
            res[r][k] = first;
            if (!stable) flicker = 1;

            printf("Vector #%d %-7s Hall = ", k + 1, ALIGN_NAME[k]);
            print_bits(first);
            printf("%s\r\n", stable ? "" : "   <-- PARPADEA");
        }
    }
    bridge_apply(ALL_FLOAT, 0u);

    /* Validación */
    uint8_t ok = !flicker;
    for (int k = 0; k < 6 && ok; k++) {
        if (res[0][k] == 0u || res[0][k] == 7u) ok = 0;
        for (int j = k + 1; j < 6; j++) {
            if (res[0][k] == res[0][j]) ok = 0;
        }
        for (uint32_t r = 1; r < ALIGN_ROUNDS; r++) {
            if (res[r][k] != res[0][k]) ok = 0;
        }
    }

    printf("\r\nResultado: %s\r\n", ok ? "OK - 6 estados distintos y repetibles"
                                       : "REVISAR (ver SPEC 6.2 punto 7)");

    /* Sensor pegado: su bit vale lo mismo en todos los vectores */
    uint8_t stuck = 0;
    for (int bit = 2; bit >= 0; bit--) {
        uint32_t ones = 0;
        for (uint32_t r = 0; r < ALIGN_ROUNDS; r++)
            for (int k = 0; k < 6; k++) ones += (res[r][k] >> bit) & 1u;
        if (ones == 0u || ones == ALIGN_ROUNDS * 6u) {
            stuck++;
            printf("HALL_%c no cambia (siempre %u): revisa sensor, cable y pull-up\r\n",
                   'A' + (2 - bit), ones ? 1u : 0u);
        }
    }
    if (stuck == 3u) printf("Ningun Hall cambio: el rotor no se movio (puente, 12 V) o los Hall no tienen 5 V\r\n");
    printf("\r\nCopia esto en bldc_config.h:\r\n\r\n");
    printf("static const int8_t HALL_TO_STEP[8] = {\r\n");
    for (uint8_t code = 0; code < 8u; code++) {
        int k_found = -1;
        if (code != 0u && code != 7u) {
            for (int k = 0; k < 6; k++) {
                if (res[0][k] == code) { k_found = k; break; }
            }
        }
        printf("    [0b");
        print_bits(code);
        printf("] = %2d,\r\n", k_found);
    }
    printf("};\r\n\r\nFin de la prueba. Reset para modo normal.\r\n");
}

/* ================================================================== */
/* API                                                                */
/* ================================================================== */
void bldc_init(void)
{
    /* Puente apagado antes de arrancar el PWM */
    for (int i = 0; i < 3; i++) {
        HAL_GPIO_WritePin(SD_PORT[i], SD_PIN[i], GPIO_PIN_RESET);
    }
    s_arr_plus1 = __HAL_TIM_GET_AUTORELOAD(&htim1) + 1u;
#if GATE_DRIVER_IR2101
    /* Preload de CCR apagado: un CCR = 0 debe cortar el PWM de inmediato,
     * antes de encender el MOSFET bajo del mismo medio puente. */
    htim1.Instance->CCMR1 &= ~(TIM_CCMR1_OC1PE | TIM_CCMR1_OC2PE);
    htim1.Instance->CCMR2 &= ~(TIM_CCMR2_OC3PE);
#endif
    for (int i = 0; i < 3; i++) {
        __HAL_TIM_SET_COMPARE(&htim1, TIM_CH[i], 0u);
        HAL_TIM_PWM_Start(&htim1, TIM_CH[i]);   /* también activa MOE en TIM1 */
    }

    HAL_ADCEx_Calibration_Start(&hadc1, ADC_SINGLE_ENDED);
    HAL_ADC_Start_DMA(&hadc1, (uint32_t *)(uintptr_t)s_adc, 2);

    printf("\r\nDriver BLDC listo (%s). Duty max %u pm.%s\r\n",
           GATE_DRIVER_IR2101 ? "IR2101" : "IR2104", (unsigned)DUTY_MAX_PM,
           table_is_filled() ? "" : " AVISO: HALL_TO_STEP vacia.");

    /* ¿FRENO presionado al encender? -> prueba de alineación */
    uint8_t held = 1;
    for (int i = 0; i < 50; i++) {
        if (HAL_GPIO_ReadPin(BRAKE_GPIO_Port, BRAKE_Pin) != GPIO_PIN_RESET) held = 0;
        HAL_Delay(1);
    }
    if (held) {
        alignment_test();
    }
    enter_idle();
}

void bldc_loop(void)
{
    static uint32_t last_ms, last_ramp_ms, oc_ms;
    static bldc_fault_t printed_fault = BLDC_FAULT_NONE;

    uint32_t now = HAL_GetTick();
    if (now == last_ms) return;           /* todo corre a 1 ms */
    last_ms = now;

    /* --- ADC: leer la conversión anterior y lanzar la siguiente --- */
    uint16_t i_raw = s_adc[1];
    HAL_ADC_Start_DMA(&hadc1, (uint32_t *)(uintptr_t)s_adc, 2);  /* si sigue ocupado, regresa BUSY */

    /* --- Entradas --- */
    input_update(&s_b1);
    input_update(&s_brake);
    input_update(&s_dir);
    uint8_t b1_press = take_event(&s_b1);
    (void)take_event(&s_brake);
    (void)take_event(&s_dir);

    /* --- Sobrecorriente (en cualquier estado activo) --- */
    if (s_state != BLDC_FAULT && adc_to_ma(i_raw) > I_TRIP_MA) {
        if (++oc_ms >= I_TRIP_TIME_MS) enter_fault(BLDC_FAULT_OVERCURRENT);
    } else {
        oc_ms = 0;
    }

    /* --- Máquina de estados --- */
    switch (s_state) {
    case BLDC_IDLE:
        if (s_brake.stable) {
            enter_brake();
        } else if (b1_press) {
            if (!table_is_filled()) enter_fault(BLDC_FAULT_TABLE);
            else                    enter_run();
        }
        break;

    case BLDC_RUN:
        if (s_brake.stable) { enter_brake(); break; }
        if (b1_press)       { enter_idle();  break; }

        if ((now - last_ramp_ms) >= RAMP_PERIOD_MS) {
            last_ramp_ms = now;
            uint16_t target = pot_target_pm();
            uint16_t d = s_duty_pm;
            if (d < target)      d = (uint16_t)(((uint32_t)(target - d) > RAMP_STEP_PM) ? d + RAMP_STEP_PM : target);
            else if (d > target) d = (uint16_t)(((uint32_t)(d - target) > RAMP_STEP_PM) ? d - RAMP_STEP_PM : target);
            if (d != s_duty_pm) {
                __disable_irq();
                s_duty_pm = d;
                commutate();             /* actualiza el CCR de la fase alta */
                __enable_irq();
            }
        }

        if (s_state == BLDC_RUN && s_duty_pm > STALL_DUTY_PM &&
            (now - s_last_hall_ms) > STALL_TIME_MS) {
            enter_fault(BLDC_FAULT_STALL);
        }
        break;

    case BLDC_BRAKE:
        if (!s_brake.stable) enter_idle();
        break;

    case BLDC_FAULT:
        if (b1_press) {
            uint8_t h = read_hall();
            if (h != 0u && h != 7u && adc_to_ma(i_raw) <= I_TRIP_MA) enter_idle();
        }
        break;
    }

    /* --- Reporte de fallas (solo depuración) --- */
    if (s_fault != printed_fault) {
        printed_fault = s_fault;
        if (s_fault != BLDC_FAULT_NONE) {
            printf("FAULT: %s\r\n", FAULT_NAME[s_fault]);
        }
    }

    /* --- LED de estado --- */
    GPIO_PinState led;
    switch (s_state) {
    case BLDC_RUN:   led = GPIO_PIN_SET; break;
    case BLDC_BRAKE: led = ((now / LED_BRAKE_HALF_MS) & 1u) ? GPIO_PIN_SET : GPIO_PIN_RESET; break;
    case BLDC_FAULT: led = ((now / LED_FAULT_HALF_MS) & 1u) ? GPIO_PIN_SET : GPIO_PIN_RESET; break;
    default:         led = GPIO_PIN_RESET; break;
    }
    HAL_GPIO_WritePin(LD2_GPIO_Port, LD2_Pin, led);
}

bldc_state_t bldc_get_state(void) { return s_state; }
bldc_fault_t bldc_get_fault(void) { return s_fault; }
