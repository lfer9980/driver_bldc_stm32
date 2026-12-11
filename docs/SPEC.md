# SPEC — Driver BLDC con STM32 (NUCLEO-F334R8)

**Rev. C (2026-12-10):** gate driver IR2101 (el que se consiguió); el firmware soporta IR2101 e IR2104 con `GATE_DRIVER_IR2101`.
**Rev. B (2026-12-10):** parámetros con los nombres del firmware, C16 en el potenciómetro, LED en BRAKE, lista de compras con cantidades mínimas.

**Motor:** Anaheim Automation BLWR231D-36V-4000 (BLDC, 3 fases en delta, sensores Hall)
**Fuente:** S-400-12 (12 V DC, 33 A)
**Controlador:** NUCLEO-F334R8 (STM32F334R8T6, 72 MHz) con CubeMX + HAL
**Etapa de potencia:** 3× IR2101 (o IRS2104/IR2104, mismos pines) + 6× IRFZ44N
**Filosofía:** versión mínima primero. La STM32 sustituye al driver comercial: conmuta, regula el duty y protege. Sin lazo cerrado ni telemetría.

---

## 1. Datos de partida

### 1.1 Motor (hoja de datos actual de la serie BLWR23, variante 231)

| Parámetro | Valor | En SI |
|---|---|---|
| Voltaje / velocidad nominal | 36 V / 4000 rpm | — |
| Potencia nominal | 21 W (la placa de 2007 dice 25 W) | — |
| Par nominal / pico | 7.8 / 23.4 oz-in | 0.055 / 0.165 N·m |
| Corriente nominal | 1.04 A | — |
| R / L línea a línea | 4.2 Ω / 9.7 mH | τe ≈ 2.3 ms |
| Kt | 7.5 oz-in/A | ≈ 0.053 N·m/A |
| Bobinado / polos | Delta, 4 polos según la hoja (se confirma en F0) | 2 pares de polos |
| Sensores Hall | Colector abierto, 4.5–28 V, a 120° eléctricos | Necesitan pull-up |

> El sufijo `-2500DI` corresponde a un encoder de 2500 CPR que **no está montado**. No se usa en la versión mínima.

### 1.2 Colores de cable (según la hoja; se verifican en F0)

| Color | Función | Calibre esperado |
|---|---|---|
| Amarillo | Fase A | Grueso |
| Rojo | Fase B | Grueso |
| Negro | Fase C | Grueso |
| Rojo | Alimentación Hall (+5 V) | Delgado |
| Negro | Tierra Hall | Delgado |
| Azul | Hall A | Delgado |
| Verde | Hall B | Delgado |
| Blanco | Hall C | Delgado |

⚠️ **Hay dos rojos y dos negros.** Nunca conectes la alimentación Hall a una fase ni al revés. El procedimiento de F0 los separa con el multímetro.

### 1.3 ¿Qué se pierde al usar 12 V en lugar de 36 V?

"Trifásico" no significa 36 V de corriente alterna. El motor espera un **bus de 36 V DC**, y el inversor lo convierte en tres fases conmutadas. La fuente de 12 V DC es del tipo correcto; solo tiene un tercio del nivel.

Regla mental: **el voltaje pone el techo de velocidad; la corriente da el par.**

| Magnitud | A 36 V (nominal) | A 12 V (este proyecto) | Por qué |
|---|---|---|---|
| Velocidad sin carga | ≈ 4,500 rpm | **≈ 1,500 rpm** (⅓) | La back-EMF crece con la velocidad; el motor deja de acelerar cuando iguala al voltaje de bus |
| Par a baja velocidad | Lo limita el driver | **≈ 0.15 N·m** (cerca del pico) | Rotor bloqueado: I = 12 V / 4.2 Ω ≈ 2.9 A → T = Kt·I. El par depende de la corriente, no del voltaje |
| Par nominal (1.04 A) disponible hasta… | ≈ 4,000 rpm | **≈ 950 rpm** | Arriba de eso, la back-EMF ya no deja pasar 1.04 A |
| Potencia mecánica máxima | 21–25 W (límite térmico) | **≈ 8 W teóricos** | P_max = V²/(4R) = 144/16.8 ≈ 8.6 W, a media velocidad y medio par |

**Lo que se gana:** corrientes moderadas, MOSFETs fríos, menos riesgo y componentes con mucho margen.
**Ojo:** con rotor bloqueado circulan ~2.9 A, casi 3 veces la corriente nominal. El motor se calienta si se queda trabado, por eso existe la protección de bloqueo (REQ-MIN-09).

Para recuperar las 4000 rpm hay que subir el bus a 36 V (ver §8, E7).

---

## 2. Arquitectura

```
 12 V ──FU1 3 A─┬──────────────┬─────────────────────────┐
                │ C11 1000 µF  │ VCC de U1..U3 (12 V)    │
                │              │                          │
          ┌─────┴─────┐  ┌─────┴─────┐  ┌──────────┐      │
 PWM_A ──►│ U1 IR2101 │  │ U2 IR2101 │  │U3 IR2101 │◄── PWM_C
 SD_A  ──►│ Q1 alto   │  │ Q3 alto   │  │ Q5 alto  │◄── SD_C
          │ Q2 bajo   │  │ Q4 bajo   │  │ Q6 bajo  │
          └─────┬─────┘  └─────┬─────┘  └────┬─────┘
           Fase A│        Fase B│        Fase C│      PWM_B, SD_B → U2
                └──────────► MOTOR ◄─────────┘
          Fuentes de Q2, Q4, Q6 ── RS1 0.1 Ω ── GND
                                    │
                          RC ──► ADC (I_BUS)

 Hall A/B/C (colector abierto) ── pull-up 4.7 kΩ a 3.3 V ──► EXTI
 Potenciómetro ──► ADC     Botones/switch ──► GPIO     LD2 ◄── estado
```

### 2.1 Cómo se maneja cada fase

El cableado es el mismo con IR2101 o IR2104: **pin 2 ← PWM_x** y **pin 3 ← SD_x**. Lo que cambia es el significado del pin 3, y se elige en `bldc_config.h` con `GATE_DRIVER_IR2101`.

| Estado de la fase | **IR2101** (instalado) | IR2104 / IRS2104 | Resultado |
|---|---|---|---|
| **Alta (+)** | HIN = PWM, LIN = 0 | IN = PWM, SD̅ = 1 | IR2101: MOSFET alto pulsa; en el tiempo apagado la corriente circula por el diodo del MOSFET bajo. IR2104: alto y bajo se alternan |
| **Baja (−)** | HIN = 0, LIN = 1 | IN = 0, SD̅ = 1 | MOSFET bajo encendido fijo |
| **Flotando** | HIN = 0, LIN = 0 | SD̅ = 0 | Ambos apagados |

**Con IR2101 el firmware pone el tiempo muerto.** El IR2101 no tiene *dead time* ni bloqueo cruzado: si HIN y LIN del mismo medio puente valen 1 a la vez, hay corto del bus. El firmware siempre apaga primero, espera ~2–3 µs y luego enciende. También deshabilita el *preload* de los CCR para que un "PWM a 0" corte en el acto.

En cada paso de la conmutación hay **una fase alta, una baja y una flotando**. La STM32 solo decide cuál es cuál según los Hall, y fija el duty.

---

## 3. Versión mínima — requisitos

| ID | Requisito |
|---|---|
| REQ-MIN-01 | Conmutación de 6 pasos por sensores Hall, con PWM de 20 kHz en la fase alta |
| REQ-MIN-02 | Velocidad en lazo abierto: el potenciómetro fija el duty de 0 a 95 % (el 100 % no es posible por el *bootstrap*) |
| REQ-MIN-03 | **Arranque/paro** con el botón B1: cada pulsación alterna entre RUN e IDLE |
| REQ-MIN-04 | **Rampa**: el duty aplicado sigue al del potenciómetro a 1 % cada 10 ms como máximo (≈ 1 s de 0 a 95 %) |
| REQ-MIN-05 | **Dirección** por switch. Solo se acepta el cambio en IDLE; si cambia en RUN, se ignora hasta parar |
| REQ-MIN-06 | **Freno**: mientras se mantenga el botón, las 3 fases bajas encendidas (frenado dinámico). Al soltarlo → IDLE en rueda libre |
| REQ-MIN-07 | **Rueda libre** en IDLE: las 3 fases flotando |
| REQ-MIN-08 | **Falla por Hall inválido**: estado 000 o 111 → FAULT |
| REQ-MIN-09 | **Falla por bloqueo**: duty > 15 % y sin cambio de Hall en 500 ms → FAULT |
| REQ-MIN-10 | **Falla por sobrecorriente**: corriente de bus filtrada > 2.5 A → FAULT |
| REQ-MIN-11 | En FAULT: 3 fases flotando y LD2 parpadeando a 4 Hz. Se sale con B1, y solo si ya no hay falla activa |
| REQ-MIN-12 | LD2 fijo en RUN, apagado en IDLE, parpadeo lento (1 Hz) en BRAKE |
| REQ-MIN-13 | Puente apagado por hardware mientras la STM32 arranca o se resetea (pull-down de 10 kΩ en cada SD) |
| REQ-MIN-14 | **Modo prueba de alineación**: si FRENO está presionado al encender, ejecuta la secuencia de §6.2 e imprime los Hall por UART2 (115200, solo depuración). Al final imprime la tabla `HALL_TO_STEP` lista para pegar |

### 3.1 Máquina de estados

```
            B1                     FRENO presionado
  IDLE ───────────► RUN ─────────────────────► BRAKE
   ▲ ◄─────────────  │                           │
   │       B1        │ falla                     │ FRENO suelto
   │                 ▼                           ▼
   └──── B1 ───── FAULT                         IDLE
        (si ya no hay falla)

  IDLE también entra a BRAKE con FRENO. Cualquier estado entra a FAULT ante una falla.
```

### 3.2 Parámetros de firmware (`Core/Inc/bldc_config.h`)

Los duty van en **por mil (pm)**: 1000 pm = 100 %. El firmware lee el ARR de TIM1 al arrancar, así que no depende del reloj.

| Constante | Valor | Nota |
|---|---|---|
| PWM | 20 kHz | TIM1, PSC = 0, ARR = 3599 a 72 MHz (se configura en CubeMX) |
| `DUTY_MAX_PM` | **300** de fábrica → 950 en F4 | Nunca más de 950: límite del *bootstrap* |
| `DUTY_TEST_PM` | 100 | Prueba de alineación |
| `DUTY_DEADBAND_PM` | 30 | Potenciómetro debajo de 3 % = cero |
| `RAMP_STEP_PM` / `RAMP_PERIOD_MS` | 10 / 10 ms | 0 a 95 % en ≈ 1 s |
| `STALL_DUTY_PM` / `STALL_TIME_MS` | 150 / 500 ms | Bloqueo |
| `I_TRIP_MA` / `I_TRIP_TIME_MS` | 2500 / 3 ms | 2.5 A → 0.25 V en RS1 → ≈ 310 cuentas ADC |
| `GATE_DRIVER_IR2101` | **1** | 1 = IR2101 (HIN/LIN), 0 = IR2104 (IN/SD̅). Tiene que coincidir con el chip instalado |
| `DEADTIME_LOOPS` / `BOOTSTRAP_PRECHARGE_MS` | 40 (≈ 2–3 µs) / 2 ms | Tiempo muerto por software (IR2101) y precarga del *bootstrap* al arrancar |
| `HALL_TO_STEP[8]` | todo en −1 | Se llena con la prueba de alineación (§6.2). Vacía = el motor no arranca |

---

## 4. Mapa de pines (preliminar; se confirma en el `.ioc`)

| Señal | Pin | Header Arduino | Periférico | Nota |
|---|---|---|---|---|
| PWM_A | PA8 | D7 | TIM1_CH1 | → IN de U1 |
| PWM_B | PA9 | D8 | TIM1_CH2 | → IN de U2 |
| PWM_C | PA10 | D2 | TIM1_CH3 | → IN de U3 |
| SD_A | PB10 | D6 | GPIO salida | → SD de U1, pull-down de 10 kΩ |
| SD_B | PC7 | D9 | GPIO salida | → SD de U2, pull-down de 10 kΩ |
| SD_C | PB6 | D10 | GPIO salida | → SD de U3, pull-down de 10 kΩ |
| HALL_A | PB3 | D3 | EXTI3 | Pull-up de 4.7 kΩ a 3.3 V |
| HALL_B | PB5 | D4 | EXTI5 | Pull-up de 4.7 kΩ a 3.3 V |
| HALL_C | PB4 | D5 | EXTI4 | Pull-up de 4.7 kΩ a 3.3 V |
| POT | PA0 | A0 | ADC1_IN1 | Potenciómetro entre 3.3 V y GND, C16 de 100 nF en el cursor |
| I_BUS | PA1 | A1 | ADC1_IN2 | Shunt con filtro RC |
| RUN | PC13 | B1 integrado | GPIO entrada | Activo en bajo |
| DIR | PA6 | D12 | GPIO entrada | Pull-up interno; switch a GND |
| FRENO | PA7 | D11 | GPIO entrada | Pull-up interno; botón a GND |
| LED | PA5 | LD2 integrado | GPIO salida | — |
| UART debug | PA2/PA3 | VCP del ST-LINK | USART2 | Solo para la prueba de alineación |

- Los Hall usan 3 líneas EXTI distintas (3, 4 y 5) para que cada una tenga su propio bit de interrupción.
- En CubeMX, depuración en **Serial Wire**, para liberar PB3 y PB4 de JTAG.
- La STM32 nunca ve 5 V: los Hall son de colector abierto con pull-up a 3.3 V.

---

## 5. F0 — Identificar fases y sensores (paso a paso, sin la STM32)

**Material:** multímetro, fuente de 5 V (sirve el pin 5V de la Nucleo conectada por USB), 3 LEDs, 3 resistencias de 1 kΩ, cinta de aislar y plumón.
**Regla:** la fuente de 12 V queda **apagada y desconectada** durante todo F0.

### Paso 1 — Separar por calibre
1. Extiende los 8 cables sobre la mesa.
2. Aparta los **3 gruesos** (fases) de los **5 delgados** (Hall).
3. Si todos se ven iguales, no pasa nada: el paso 2 los separa.

### Paso 2 — Encontrar las fases con el multímetro (Ω)
1. Mide la resistencia entre cada par de cables candidatos a fase (amarillo, rojo grueso, negro grueso).
2. **Las tres combinaciones deben marcar ≈ 4.2 Ω** (algo más con las puntas del multímetro; 4–5 Ω es normal).
3. Entre una fase y cualquier cable Hall: **abierto (OL)**.
4. Entre cables Hall puede salir abierto o un valor raro de semiconductor, **nunca ≈ 4 Ω**.
5. Si un rojo o un negro marca ≈ 4.2 Ω contra el amarillo, es fase. El otro del mismo color es Hall.
6. Etiqueta con cinta: **A** = amarillo, **B** = rojo de fase, **C** = negro de fase.

### Paso 3 — Confirmar fases con el "freno a mano"
1. Gira la flecha a mano con las 3 fases sueltas: gira libre y con un ligero "cogging".
2. Une las 3 fases con un caimán y gira otra vez: ahora **se siente frenada**, porque las bobinas en corto frenan el rotor.
3. Si se siente frenada, las 3 fases están bien identificadas. Separa las fases antes de seguir.

### Paso 4 — Alimentar los Hall
1. Rojo delgado → **+5 V**. Negro delgado → **GND**.
2. En cada salida (azul, verde, blanco), conecta **LED + resistencia de 1 kΩ hacia +5 V**: ánodo del LED a +5 V por la resistencia, cátodo al cable Hall.
3. Como la salida es de colector abierto, **LED encendido = Hall en 0** y **LED apagado = Hall en 1**.
4. ⚠️ Esto es solo para el banco. En el circuito final, los pull-ups van a **3.3 V**, no a 5 V.

### Paso 5 — Registrar la secuencia
1. Marca la flecha con un trozo de cinta para ver las vueltas.
2. Gira **muy despacio** en un sentido. Define cuál: por ejemplo, horario visto desde el frente de la flecha.
3. Anota el estado (A B C) cada vez que cambie un LED. Usa 1 = LED apagado.
4. Llena la tabla:

| Paso | Hall A (azul) | Hall B (verde) | Hall C (blanco) |
|---|---|---|---|
| 1 | | | |
| 2 | | | |
| 3 | | | |
| 4 | | | |
| 5 | | | |
| 6 | | | |

**Criterios de OK:**
- Aparecen **6 estados distintos** y luego se repiten.
- **Nunca** aparece 000 ni 111.
- Entre un paso y el siguiente **cambia un solo bit**.

Si aparece 000 o 111, revisa la alimentación de los Hall o un cable suelto.

### Paso 6 — Contar pares de polos
1. Da **una vuelta completa** a la flecha y cuenta cuántas veces se repite la secuencia de 6 estados.
2. Repeticiones = **pares de polos**. Con 4 polos esperamos **2**.
3. Anota el resultado. El firmware lo usa para mostrar rpm si después se agrega pantalla.

### Paso 7 — Registrar en el SPEC
Copia aquí la tabla del paso 5, el sentido de giro usado y los pares de polos. Con eso termina F0.

---

## 6. Plan de pruebas por fases

### 6.1 F1 — Probar el puente sin motor
1. Arma el puente. Pon el **fusible de 3 A** y deja el **motor desconectado**.
2. Sin la Nucleo conectada, alimenta 12 V: no debe calentarse nada y las salidas A/B/C deben quedar flotando (los SD están en 0 por los pull-down).
3. Conecta la Nucleo con un firmware de prueba: fase A alta con duty 10 %, B y C bajas.
4. Con el multímetro en DC, mide la salida A contra GND: ≈ 1.2 V promedio (10 % de 12 V). Repite con B y C.
5. **OK:** voltajes coherentes, nada caliente, fusible intacto.

### 6.2 F2 — Prueba de alineación y tabla de conmutación

Anaheim no publica la tabla Hall → fases de esta serie en la hoja actual, así que se obtiene con el motor mismo.

**Idea:** se energizan vectores de "una fase contra dos" (por ejemplo, A+ con B y C en −). El rotor se alinea como un imán con una brújula, y queda **justo a la mitad** de un sector Hall. Ahí la lectura del Hall es limpia y no hay ambigüedad.

1. Motor conectado y **sin carga**. Fusible puesto.
2. Enciende la Nucleo con **FRENO presionado** → modo prueba (REQ-MIN-14).
3. El firmware aplica los 6 vectores con duty de 10 % (≈ 0.4 A), 1 s cada uno, en este orden:

| # | Vector | Fase A | Fase B | Fase C | Ángulo eléctrico | Hall leído |
|---|---|---|---|---|---|---|
| 1 | A+ BC− | + | − | − | 0° | |
| 2 | AB+ C− | + | + | − | 60° | |
| 3 | B+ AC− | − | + | − | 120° | |
| 4 | BC+ A− | − | + | + | 180° | |
| 5 | C+ AB− | − | − | + | 240° | |
| 6 | CA+ B− | + | − | + | 300° | |

4. El rotor debe avanzar a "pasos", como un motor a pasos. Con 2 pares de polos, los 6 vectores dan **media vuelta**.
5. Anota el Hall que imprime la UART en cada vector.
6. **OK:** 6 estados distintos, en el mismo orden (o el inverso) que la tabla de F0.
7. **Si alguna lectura parpadea entre dos estados**, ese sensor quedó justo en el borde de su sector. Algunos motores colocan los Hall con otro desfase. Repite la prueba con los vectores de dos fases (A+ B−, A+ C−, …); en ese caso la tabla de abajo se desplaza 30° y hay que ajustarla.

**Tabla de conmutación resultante.** Para máximo par, en cada sector se aplica el vector de dos fases que va **90° eléctricos adelante** del rotor (sentido +) o **90° atrás** (sentido −):

| Hall leído en el vector… | Sentido + (alta / baja / flotando) | Sentido − (alta / baja / flotando) |
|---|---|---|
| #1 (0°) | B+ C− (A flota) | C+ B− (A flota) |
| #2 (60°) | B+ A− (C flota) | A+ B− (C flota) |
| #3 (120°) | C+ A− (B flota) | A+ C− (B flota) |
| #4 (180°) | C+ B− (A flota) | B+ C− (A flota) |
| #5 (240°) | A+ B− (C flota) | B+ A− (C flota) |
| #6 (300°) | A+ C− (B flota) | C+ A− (B flota) |

Al final, la UART imprime el bloque `static const int8_t HALL_TO_STEP[8] = { … };` ya lleno. Cópialo en `bldc_config.h`, compila y vuelve a programar.

### 6.3 F3 — Primer giro
1. `DUTY_MAX_PM` ya viene en 300 (30 %): déjalo así para esta prueba.
2. RUN con el potenciómetro al mínimo y súbelo poco a poco.
3. **OK:** gira suave en ambos sentidos. En vacío, la corriente de bus a 30 % debe ser baja (décimas de amperio).
4. **Si con "sentido +" gira al revés de lo que esperabas, no es error:** el sentido + es eléctrico. Usa el switch DIR para el que quieras.
5. **Si vibra, zumba, se calienta o consume mucha corriente en vacío:** los Hall leídos no coinciden con la tabla. Repite F2 y revisa que A/B/C del motor estén en A/B/C del puente.

### 6.4 F4 — Funciones completas
1. Cambia `DUTY_MAX_PM` a 950 en `bldc_config.h`.
2. Prueba cada requisito:
   - Rampa (REQ-04)
   - Dirección (REQ-05)
   - Freno (REQ-06)
   - Bloqueo: detén la flecha con un trapo (REQ-09)
   - Hall inválido: desconecta un Hall (REQ-08)
3. **OK:** cada falla lleva a FAULT y B1 la libera. El fusible queda intacto.

---

## 7. Seguridad (leer antes de energizar)

1. **Fusible de 3 A siempre puesto.** La fuente da 33 A y no limita nada: un corto en un medio puente funde pistas antes de que la fuente reaccione. Si el fusible se abre en arranques normales, sube a 4 A, **nunca más de 5 A**.
2. **Tierras unidas en un solo punto:** la GND de la Nucleo va al lado de tierra del shunt (RS1), no a otro lugar del bus.
3. **Primera energización** con el motor desconectado (F1) y después con duty limitado (F2–F3).
4. El capacitor de 1000 µF va **pegado al puente**, no en la fuente.
5. No toques los MOSFETs altos energizados: su fuente conmuta a 12 V.
6. Si giras el motor a mano con el puente conectado, genera voltaje que regresa al bus por los diodos de los MOSFETs. A mano no pasa nada; con taladro, no.

---

## 8. Versión extendida — lo que podría ser (opcional)

Cada extra es independiente. Se agrega sobre la versión mínima sin rehacerla.

| ID | Extra | Qué agrega | BOM adicional |
|---|---|---|---|
| E1 | **Lazo cerrado de velocidad (PI)** | Mantiene las rpm aunque cambie la carga. La velocidad sale del periodo entre cambios de Hall | Nada (firmware) |
| E2 | **Límite de corriente por hardware** | El comparador interno de la F334 dispara el *break* de TIM1 y corta el PWM en ns, no en ms | Nada (usa RS1) |
| E3 | **Conmutación 100 % por hardware** | TIM3 en modo "interfaz Hall" dispara el evento COM de TIM1; la CPU no interviene. Con IR2101 también deja el *dead time* al hardware de TIM1 | Ya tienes los IR2101: solo hay que mover los LIN a los pines CHxN de TIM1 (se eligen y verifican en CubeMX) |
| E4 | **Encoder óptico** | Velocidad y posición finas a baja velocidad | Encoder incremental (p. ej. CUI AMT102-V, o el adder Anaheim -2500DI) + **AM26LV32** si es diferencial |
| E5 | **Pantalla de estado** | rpm, duty, dirección y falla en pantalla | OLED I2C SSD1306 de 0.96" (sirve la de Led Rush) |
| E6 | **Telemetría + identificación** | CSV por UART → modelo en MATLAB → ganancias calculadas para E1 | Nada (usa el VCP) |
| E7 | **Operar a 36 V** | Las 4000 rpm y los 21–25 W nominales | Fuente de 36 V ≥ 2 A (o elevador 12→36 V ≥ 100 W), regulador a 12 V para el VCC de los gate drivers (LM7812 o buck), capacitor de bus 63 V, MOSFETs **IRF540N** (100 V) por margen, TVS **1.5KE43A** en el bus contra la energía del frenado |
| E8 | **FOC (control vectorial)** | Par suave sin "escalones" y más eficiencia | Requiere E4 + 2 shunts más (uno por fase) + amplificación (OPAMP2 interno de la F334 o un MCP6002) |
| E9 | **Shield todo en uno** | Alternativa a todo el hardware de potencia | X-NUCLEO-IHM07M1 (L6230, 8–48 V, 1.4 A rms): se enchufa a la Nucleo y trae entradas Hall, encoder y shunts |

---

## 9. BOM — versión mínima

| Ref. | Cant. | Componente | Valor / modelo | Nota |
|---|---|---|---|---|
| U1–U3 | 3 | Gate driver de medio puente | **IR2101** (instalado; también sirven IRS2104/IR2104 cambiando `GATE_DRIVER_IR2101`), circuito integrado de 8 patas en encapsulado DIP-8 (no es un DIP switch) | IR2101: umbral lógico de 2.7–3 V según la revisión de la hoja; con 3.3 V funciona con poco margen. Sin *dead time* interno |
| Q1–Q6 | 6 | MOSFET canal N | IRFZ44N (TO-220) | Impares = alto, pares = bajo. Sin disipador a ≤ 3 A |
| D1–D3 | 3 | Diodo *bootstrap* | UF4007 (o 1N4148) | Ánodo a VCC, cátodo a VB |
| C1–C3 | 3 | Capacitor *bootstrap* | 1 µF electrolítico, ≥ 25 V | **+ a VB (pin 8), − a VS (pin 6)**, nunca a GND |
| C4–C6 | 3 | Desacoplo VCC | 10 µF 25 V | Pegado al pin VCC de cada driver |
| C7–C9 | 3 | Desacoplo VCC | 100 nF cerámico | En paralelo con C4–C6 |
| R1–R6 | 6 | Resistencia de compuerta | 10 Ω ¼ W | En serie con cada compuerta |
| R7–R12 | 6 | Pull-down compuerta-fuente | 10 kΩ ¼ W | MOSFET apagado sin señal |
| R13–R15 | 3 | Pull-down de SD | 10 kΩ ¼ W | Puente apagado al resetear |
| RS1 | 1 | Shunt de corriente | 0.1 Ω 2 W | Retorno común de Q2, Q4 y Q6 |
| R16, C10 | 1 + 1 | Filtro RC del shunt | 1 kΩ + 1 µF | τ = 1 ms → promedio de corriente de bus |
| C11 | 1 | Capacitor de bus | 1000 µF 35 V electrolítico | Pegado al puente |
| C12 | 1 | Desacoplo de bus | 100 nF cerámico | En paralelo con C11 |
| FU1 | 1 | Fusible + portafusible | 3 A rápido, 5×20 mm | En el +12 V |
| R17–R19 | 3 | Pull-up Hall | 4.7 kΩ ¼ W | A **3.3 V** |
| C13–C15 | 3 | Filtro Hall | 1 nF cerámico | Salida Hall a GND |
| RV1 | 1 | Potenciómetro | 10 kΩ lineal | Velocidad |
| C16 | 1 | Filtro del potenciómetro | 100 nF cerámico | Cursor a GND |
| SW1 | 1 | Switch | 1 polo, 2 tiros (o 1 polo, 1 tiro) | Dirección |
| SW2 | 1 | Push button | Normalmente abierto | Freno |
| J1–J3 | 3 | Borneras | 2, 3 y 5 vías | 12 V, fases, Hall |
| — | 1 | Placa perforada | ~10×15 cm | — |
| — | — | Cable | Calibre 18–20 (potencia y fases), 22–24 (señales) | — |
| — | 3 | Base para circuito integrado de 8 patas | DIP-8 | Para no soldar los drivers directo |

---

## 10. Lista de compras (para conseguirlo de volada)

Las cantidades son **las mínimas**. Entre paréntesis, repuestos **opcionales**: los MOSFET, los drivers y el fusible son lo primero que muere si algo se conecta mal. No hacen falta para que funcione.

> **Ojo con "DIP-8":** es el tipo de encapsulado, no un DIP switch. Se pide como "IR2101 DIP-8" o "IR2101PBF": un chip negro de 8 patas de agujero pasante, que entra en protoboard o en una base.

**Tienda de electrónica (AG Electrónica, UNIT Electronics, Mercado Libre o local):**
- [x] 3× **IR2101** (ya conseguidos), chip de 8 patas DIP-8. También sirve IRS2104/IR2104 *(opcional: +1 de repuesto)*
- [ ] 3× **base para circuito integrado de 8 patas** (DIP-8)
- [ ] 6× **IRFZ44N** *(opcional: +2 de repuesto)*
- [ ] 3× **UF4007** (o 1N4148)
- [ ] 3× electrolítico **1 µF ≥ 25 V** (bootstrap)
- [ ] 3× electrolítico **10 µF 25 V**
- [ ] 5× capacitor cerámico **100 nF**
- [ ] 3× capacitor cerámico **1 nF**
- [ ] 1× electrolítico **1000 µF 35 V**
- [ ] 1× capacitor **1 µF** (filtro del shunt)
- [ ] 1× resistencia **0.1 Ω 2 W**
- [ ] 6× resistencia **10 Ω ¼ W**
- [ ] 9× resistencia **10 kΩ ¼ W**
- [ ] 3× resistencia **4.7 kΩ ¼ W**
- [ ] 4× resistencia **1 kΩ ¼ W** (1 del filtro del shunt + 3 de la prueba de Hall)
- [ ] 3× **LED** de 5 mm (prueba de Hall en F0)

**Ferretería eléctrica o Steren:**
- [ ] 1× **fusible 3 A rápido 5×20 mm** + 1× portafusible *(opcional: +1 fusible)*
- [ ] 1× **potenciómetro 10 kΩ lineal** + perilla
- [ ] 1× **switch** de palanca (dirección)
- [ ] 1× **push button** normalmente abierto (freno)
- [ ] 3× **bornera** (2, 3 y 5 vías)
- [ ] 1× **placa perforada** ~10×15 cm
- [ ] Para armar primero en protoboard (hojas 3–4 del PDF): 1× **protoboard de 830 puntos** (potencia) + 1× **de 400 puntos** (interfaz) + jumpers
- [ ] Cable calibre 18–20 (rojo y negro, ~1 m) y calibre 22–24 de colores
- [ ] 2× caimanes (prueba de freno a mano en F0)

**Ya lo tienes:** NUCLEO-F334R8, fuente S-400-12, motor, multímetro, cables dupont.

---

## 11. Dónde está cada cosa

| Qué | Archivo |
|---|---|
| Firmware | `Core/Src/bldc.c`, `Core/Inc/bldc.h`, `Core/Inc/bldc_config.h` |
| Configuración de CubeMX e integración | `docs/CUBEMX.md` |
| Esquemático y armado en protoboard | `hardware/Esquematico Driver BLDC STM32.pdf`: hojas 1–2 esquemático, 3–4 protoboard (fuente: `hardware/gen_schematic.py`) |
| Riesgos | `docs/RIESGOS.md` |
| Explicador interactivo | `docs/bldc_6_pasos.html` |
