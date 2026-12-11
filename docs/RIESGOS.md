# Riesgos — Driver BLDC con STM32

Lo mínimo que hay que tener presente antes de energizar. Las mejoras opcionales están en `SPEC.md` §8.

| ID | Riesgo | Qué pasa | Mitigación | Dónde |
|---|---|---|---|---|
| RI1 | La fuente da 33 A y no limita | Un corto o *shoot-through* quema MOSFETs y pistas antes de que la fuente reaccione | **Fusible FU1 de 3 A siempre puesto**; primera energización sin motor | Esquemático hoja 1, SPEC §6.1 |
| RI2 | Dos cables rojos y dos negros | 12 V en la alimentación de los Hall los destruye | Identificar con el multímetro antes de conectar nada | SPEC §5, pasos 1–3 |
| RI3 | El IR2101 pide 2.7–3 V para un "1" (según la revisión de la hoja) | Con 3.3 V queda poco margen: con ruido puede leer mal HIN o LIN | Cables de señal cortos y lejos de las fases. Si falla, el IRS2104/IRS2101 tiene umbral de 2.5 V | BOM U1–U3 |
| RI4 | *Bootstrap* sin recarga | Con 100 % de duty el MOSFET alto se queda sin voltaje de compuerta y se calienta | `DUTY_MAX_PM` ≤ 950 | `bldc_config.h` |
| RI5 | Regeneración | Con IR2104 (PWM síncrono), bajar el duty con el motor rápido devuelve energía al bus y C11 sube unos volts. Con IR2101 no pasa: en el tiempo apagado la corriente va por el diodo del MOSFET bajo | La rampa limita qué tan rápido baja; C11 de 35 V. A 36 V o con carga pesada: TVS (extra E7) | SPEC §8 |
| RI6 | Rotor bloqueado | ~2.9 A, casi 3 veces la nominal: el motor se calienta | Falla por BLOQUEO (500 ms) y por SOBRECORRIENTE (2.5 A) | REQ-MIN-09/10 |
| RI7 | Tabla Hall equivocada | Gira al revés o consume ~10 veces más corriente en vacío | F2 antes de F3; `DUTY_MAX_PM` = 300 de fábrica; criterio de F3 = poca corriente en vacío | SPEC §6.2–6.3, HTML paso 8 |
| RI8 | Ruido en los Hall | Conmutación falsa o FAULT HALL espurio | C13–C15 de 1 nF; cables de Hall separados de los de fase (o trenzados con su GND) | Esquemático hoja 2 |
| RI9 | Tierras mal unidas | Lecturas falsas del ADC o resets de la Nucleo | GND de la Nucleo al lado de tierra de RS1 (punto estrella) | Esquemático hoja 1 |
| RI10 | El freno no pasa por RS1 | En BRAKE la protección de corriente no ve nada | A 12 V la corriente de freno se limita sola a ~2.9 A (back-EMF / R). A 36 V hay que revisarlo | — |
| RI11 | Reset o cable USB suelto con 12 V puesto | Los LIN (o SD̅) quedarían flotando | R13–R15 (pull-down de 10 kΩ): el puente queda apagado | Esquemático hoja 2 |
| RI12 | **IR2101 sin protección cruzada** | Si HIN y LIN del mismo medio puente valen 1 a la vez: corto del bus (*shoot-through*) | El firmware apaga primero, espera ~2–3 µs y luego enciende; preload de CCR deshabilitado. **`GATE_DRIVER_IR2101` debe valer 1 con IR2101.** Verificado en el banco virtual (0 eventos). FU1 como última línea | `bldc_config.h`, `bldc.c` |

## Lo que el firmware **no** hace (a propósito, versión mínima)

- **Hace un "frenazo" de 2 ms al arrancar.** Es la precarga del *bootstrap* (3 MOSFET bajos encendidos); con el motor parado no se nota.
- **No limita la corriente ciclo a ciclo.** La sobrecorriente se detecta en ~4 ms (filtro RC + 3 lecturas). Ante un corto duro, el que protege es **FU1**.
- **No mide velocidad.** El bloqueo se detecta porque los Hall dejan de cambiar.
- **No permite cambiar de sentido en marcha.** Hay que parar (B1) o frenar primero.

## Comportamientos que parecen error pero no lo son

- **Con IR2104, bajar el potenciómetro frena un poco el motor.** Con PWM síncrono, si el voltaje promedio queda abajo de la back-EMF, el motor actúa como generador (RI5). Con IR2101 simplemente desacelera por fricción.
- **"Sentido +" gira al revés de lo que esperabas.** El sentido es eléctrico; el físico depende del cableado. Usa el switch DIR.
- **El motor zumba un poco a duty bajo.** Es la conmutación de 6 pasos a baja velocidad. Es normal.
