# Configuración en STM32CubeIDE e integración del firmware

Tiempo estimado: 15 minutos. Todo lo que se configura aquí sale de `docs/SPEC.md` §4.

## 1. Crear el proyecto

1. **File → New → STM32 Project → Board Selector** → `NUCLEO-F334R8`.
2. Nombre: `driver_bldc`. Lenguaje C.
3. A la pregunta *"Initialize all peripherals with their default Mode?"* → **Yes**. Así quedan listos USART2 (VCP), LD2 (PA5) y B1 (PC13).

## 2. System Core

| Periférico | Ajuste |
|---|---|
| **SYS → Debug** | **Serial Wire**. Importante: libera PB3 y PB4 para los Hall (el default de la Nucleo usa PB3 como SWO) |
| **RCC** | Deja el default (HSE en *bypass*, viene del ST-LINK) |

**Clock Configuration:** HCLK = **72 MHz** y APB2 = 72 MHz, para que TIM1 corra a 72 MHz. Si usas otro reloj, el firmware se adapta solo porque lee el ARR, pero la frecuencia de PWM cambia.

## 3. Pines (con su *User Label*)

Las etiquetas importan: `main.h` genera `SD_A_Pin`, `HALL_A_Pin`, etc. Si no las pones, `bldc.c` usa los mismos pines por default.

| Pin | Modo | User Label | Ajustes |
|---|---|---|---|
| PA8 | TIM1_CH1 | `PWM_A` | (lo asigna TIM1) |
| PA9 | TIM1_CH2 | `PWM_B` | (lo asigna TIM1) |
| PA10 | TIM1_CH3 | `PWM_C` | (lo asigna TIM1) |
| PB10 | GPIO_Output | `SD_A` | Nivel inicial **Low**, push-pull, sin pull. Va al pin 3 (LIN del IR2101) |
| PC7 | GPIO_Output | `SD_B` | Nivel inicial **Low**, push-pull, sin pull |
| PB6 | GPIO_Output | `SD_C` | Nivel inicial **Low**, push-pull, sin pull |
| PB3 | GPIO_EXTI3 | `HALL_A` | *External Interrupt Rising/Falling edge*, **sin pull** (el pull-up es externo) |
| PB5 | GPIO_EXTI5 | `HALL_B` | Igual que HALL_A |
| PB4 | GPIO_EXTI4 | `HALL_C` | Igual que HALL_A |
| PA6 | GPIO_Input | `DIR` | **Pull-up** |
| PA7 | GPIO_Input | `BRAKE` | **Pull-up** |
| PA0 | ADC1_IN1 | `POT` | (lo asigna el ADC) |
| PA1 | ADC1_IN2 | `I_BUS` | (lo asigna el ADC) |
| PC13 | (default) | `B1` | Déjalo como viene |
| PA5 | (default) | `LD2` | Déjalo como viene |
| PA2 / PA3 | USART2 | (default) | 115200 8N1, déjalo como viene |

## 4. TIM1 (PWM de las tres fases)

- **Clock Source:** Internal Clock.
- **Channel1 / Channel2 / Channel3:** `PWM Generation CHx`. Sin CHxN: los MOSFET bajos los manejan los GPIO SD_x (LIN del IR2101).
- **Parameter Settings:**

| Parámetro | Valor |
|---|---|
| Prescaler | 0 |
| Counter Mode | Up |
| Counter Period | **3599** (→ 20 kHz a 72 MHz) |
| auto-reload preload | Enable |
| PWM mode (CH1–3) | PWM mode 1 |
| Pulse (CH1–3) | 0 |
| Output compare preload | **Disable** (con IR2101 es obligatorio; `bldc_init()` lo fuerza de todos modos) |
| CH Polarity | High |
| Break / Dead Time | Disable / 0 |

## 5. ADC1 (potenciómetro y corriente)

- **IN1:** IN1 Single-ended. **IN2:** IN2 Single-ended.
- **Parameter Settings:**

| Parámetro | Valor |
|---|---|
| Clock Prescaler | Synchronous clock mode divided by 2 |
| Resolution | 12 bits |
| Scan Conversion Mode | **Enable** |
| Continuous Conversion Mode | **Disable** (el firmware lanza una conversión cada 1 ms) |
| DMA Continuous Requests | Disable |
| End Of Conversion Selection | End of sequence of conversion |
| Overrun behaviour | Overrun data overwritten |
| Number Of Conversions | 2 |
| External Trigger | Regular Conversion launched by software |
| Rank 1 | Channel 1, Sampling Time 61.5 cycles |
| Rank 2 | Channel 2, Sampling Time 61.5 cycles |

- **DMA Settings → Add:** `ADC1`, DMA1 Channel 1, Peripheral To Memory, **Mode Normal**, Half Word / Half Word, incremento de memoria activado.

## 6. NVIC

| Interrupción | Habilitar | Prioridad |
|---|---|---|
| EXTI line3 interrupt | ✔ | 1 |
| EXTI line4 interrupt | ✔ | 1 |
| EXTI line[9:5] interrupts | ✔ | 1 |
| DMA1 channel1 global interrupt | ✔ (lo pone CubeMX) | default |

## 7. Generar e integrar

> **Este repo ya está integrado (toolchain CMake).** El `.ioc` de la raíz tiene todo lo de §2–§6. El driver ya está en `Core/` (`Src/bldc.c`, `Inc/bldc.h`, `Inc/bldc_config.h`), `CMakeLists.txt` lo compila y `main.c` ya llama a `bldc_init()`/`bldc_loop()`. Para compilar: `cmake --preset Debug && cmake --build --preset Debug`. Si regeneras desde CubeMX, lo tuyo se conserva porque está en bloques USER CODE y en el `CMakeLists.txt` de la raíz. Los pasos de abajo son para un proyecto nuevo en CubeIDE.

1. **Generate Code** (Ctrl+S).
2. Copia del `Core/` de este repo a tu proyecto: `Src/bldc.c` → `Core/Src/`, y `Inc/bldc.h` y `Inc/bldc_config.h` → `Core/Inc/`
3. En `Core/Src/main.c`, **solo dentro de los bloques USER CODE**:

```c
/* USER CODE BEGIN Includes */
#include "bldc.h"
/* USER CODE END Includes */
```

```c
  /* USER CODE BEGIN 2 */
  bldc_init();
  /* USER CODE END 2 */
```

```c
  while (1)
  {
    /* USER CODE END WHILE */

    /* USER CODE BEGIN 3 */
    bldc_loop();
  }
  /* USER CODE END 3 */
```

4. En `Core/Inc/bldc_config.h`, confirma `#define GATE_DRIVER_IR2101 1` (tus drivers son IR2101). Si algún día cambias a IR2104, ponlo en 0.
5. Compila. `printf` ya sale por USART2: el `syscalls.c` de CubeIDE llama a `__io_putchar()`, que está en `bldc.c`.

> `bldc.c` define `HAL_GPIO_EXTI_Callback()`. Si más adelante agregas otra interrupción EXTI con su propio callback, junta ambos en uno solo.

## 8. Primera vez (resumen de SPEC §6)

1. **Sin puente conectado:** programa y abre la terminal serie a 115200. Debe aparecer `Driver BLDC listo (IR2101). Duty max 300 pm. AVISO: HALL_TO_STEP vacia.` Si dice IR2104, revisa `GATE_DRIVER_IR2101` **antes** de conectar los 12 V.
2. **F1:** puente armado, sin motor, con fusible.
3. **F2:** motor conectado. Enciende con **FRENO presionado** → prueba de alineación. Copia la tabla que imprime en `bldc_config.h` y vuelve a programar.
4. **F3:** B1 = arrancar/parar, potenciómetro = velocidad (máx. 30 %).
5. **F4:** `DUTY_MAX_PM = 950` y prueba de todas las funciones.

## Códigos de LD2

| LD2 | Estado |
|---|---|
| Apagado | IDLE (rueda libre) |
| Fijo | RUN |
| Parpadeo lento (1 Hz) | BRAKE |
| Parpadeo rápido (4 Hz) | FAULT. La causa sale por la UART: HALL, TABLA, BLOQUEO o SOBRECORRIENTE |
