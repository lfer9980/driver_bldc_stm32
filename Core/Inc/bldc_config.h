/**
 * @file    bldc_config.h
 * @brief   Parámetros del driver BLDC. Lo único que normalmente se edita.
 *
 * Unidades: los duty se expresan en por mil (pm): 1000 pm = 100 %.
 * Así el código no depende del ARR que tenga TIM1 (se lee al arrancar).
 *
 * Solo lo incluye bldc.c (contiene la tabla HALL_TO_STEP).
 */
#ifndef BLDC_CONFIG_H
#define BLDC_CONFIG_H

#include <stdint.h>

/* ------------------------------------------------------------------ */
/* Gate driver                                                         */
/* ------------------------------------------------------------------ */

/** 1 = IR2101 (HIN/LIN): pin 2 = PWM_x, pin 3 = SD_x hace de LIN.
 *  0 = IR2104 / IRS2104 (IN/SD̅): pin 2 = PWM_x, pin 3 = SD_x hace de SD̅.
 *  El cableado es el MISMO; solo cambia cómo el firmware maneja las señales.
 *  ¡No te equivoques! Con IR2101 y este valor en 0, el MOSFET alto y el bajo
 *  pueden encender a la vez (corto del bus; el fusible F1 es lo que te salva). */
#define GATE_DRIVER_IR2101     1

/** Tiempo muerto por software (solo IR2101): vueltas del lazo de espera.
 *  40 ≈ 2–3 µs a 72 MHz. Cubre el retardo del IR2101 (~160 ns) y el
 *  apagado del IRFZ44N con 10 Ω de compuerta. */
#define DEADTIME_LOOPS        40u

/** Precarga del bootstrap antes de arrancar (3 MOSFET bajos encendidos). */
#define BOOTSTRAP_PRECHARGE_MS 2u

/* ------------------------------------------------------------------ */
/* Duty (PWM de la fase alta)                                          */
/* ------------------------------------------------------------------ */

/** Duty máximo que puede pedir el potenciómetro.
 *  F3 (primer giro): 300.  F4 (funciones completas): 950.
 *  NUNCA más de 950: el bootstrap necesita tiempo apagado en cada ciclo
 *  para recargar su capacitor.                                         */
#define DUTY_MAX_PM          300u

/** Duty de la prueba de alineación (≈ 0.4 A con el motor de 12 V).   */
#define DUTY_TEST_PM         100u

/** Debajo de esto el potenciómetro se considera en cero.             */
#define DUTY_DEADBAND_PM      30u

/** Rampa: el duty aplicado cambia RAMP_STEP_PM cada RAMP_PERIOD_MS.
 *  10 pm / 10 ms  →  0 a 95 % en ≈ 1 s.                               */
#define RAMP_STEP_PM          10u
#define RAMP_PERIOD_MS        10u

/* ------------------------------------------------------------------ */
/* Protecciones                                                        */
/* ------------------------------------------------------------------ */

/** Bloqueo: duty > STALL_DUTY_PM y sin cambio de Hall en STALL_TIME_MS */
#define STALL_DUTY_PM        150u
#define STALL_TIME_MS        500u

/** Sobrecorriente de bus (promedio, después del filtro RC).          */
#define I_TRIP_MA           2500u
#define I_TRIP_TIME_MS         3u   /* ms seguidos arriba del umbral   */

/** Hardware de medición de corriente                                 */
#define SHUNT_MOHM           100u   /* RS1 = 0.1 Ω                     */
#define ADC_VREF_MV         3300u
#define ADC_FULL_SCALE      4095u

/* ------------------------------------------------------------------ */
/* Interfaz                                                            */
/* ------------------------------------------------------------------ */
#define DEBOUNCE_MS           30u   /* antirrebote de botones/switch   */
#define LED_FAULT_HALF_MS    125u   /* 4 Hz en FAULT                   */
#define LED_BRAKE_HALF_MS    500u   /* 1 Hz en BRAKE                   */

/* ------------------------------------------------------------------ */
/* Prueba de alineación (SPEC §6.2)                                    */
/* ------------------------------------------------------------------ */
#define ALIGN_STEP_MS       1000u   /* tiempo en cada vector           */
#define ALIGN_ROUNDS           2u   /* vueltas eléctricas completas    */
#define ALIGN_SAMPLES         10u   /* lecturas al final de cada vector */

/* ------------------------------------------------------------------ */
/* Tabla de conmutación                                                */
/* ------------------------------------------------------------------ */
/**
 * HALL_TO_STEP[código Hall] = vector de alineación (0..5) en el que se
 * leyó ese código durante la prueba de alineación.  -1 = inválido.
 *
 * Código Hall = (HALL_A << 2) | (HALL_B << 1) | HALL_C
 *
 * CÓMO LLENARLA:
 *   1. Enciende la Nucleo con FRENO presionado (modo prueba).
 *   2. Abre la terminal serie (115200 8N1).
 *   3. Al final, la prueba imprime esta tabla ya llena: cópiala aquí.
 *
 * Mientras siga toda en -1, el motor NO arranca (FAULT "TABLA").
 * 000 y 111 siempre deben quedar en -1.
 */
static const int8_t HALL_TO_STEP[8] = {
    [0b000] = -1,
    [0b001] = -1,
    [0b010] = -1,
    [0b011] = -1,
    [0b100] = -1,
    [0b101] = -1,
    [0b110] = -1,
    [0b111] = -1,
};

#endif /* BLDC_CONFIG_H */
