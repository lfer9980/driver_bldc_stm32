# Motores a pasos vs. BLDC, y el papel del encoder

Notas de contexto para el proyecto del driver BLDC. Comparan el motor Anaheim (BLDC) con el driver de motor a pasos tipo TB6600, y explican qué agrega un encoder a cada uno.

---

## 1. La diferencia de fondo: quién manda a quién

| | Motor a pasos | BLDC |
|---|---|---|
| Fases típicas | 2 (A, B) | 3 (A, B, C) |
| Quién decide cuándo conmutar | **El driver**, por los pulsos que le mandas | **El rotor**, que avisa su posición por los Hall |
| Qué controlas | **Posición**: N pulsos = N pasos | **Velocidad** (y par, si mides corriente) |
| Sin sensor | Funciona en lazo abierto, pero puede perder pasos sin enterarse | Necesita los Hall, o estimar la posición por back-EMF (*sensorless*) |
| Par | Máximo a baja velocidad y con el motor quieto; cae rápido al subir de velocidad | Casi constante hasta cerca de la velocidad nominal |
| Consumo parado | Alto: mantiene corriente para sostener la posición | Casi nulo si no hay carga |
| Eficiencia y calor | Baja; se calienta aunque no haga trabajo | Alta |
| Ruido y vibración | Resonancias a ciertas velocidades; el micropaso las suaviza | Suave (y más con FOC) |
| Costo del sistema | Bajo: motor + driver sencillo | Medio: necesita la electrónica de conmutación |

Regla corta:
- **Motor a pasos:** posicionar algo a velocidad baja o media, barato y sin sensor.
- **BLDC:** girar de forma continua, rápido y eficiente.
- **BLDC + encoder (servo):** posicionar algo rápido y con precisión.

---

## 2. Aplicaciones industriales

### Motores a pasos
| Sector | Ejemplos |
|---|---|
| Manufactura ligera | Impresoras 3D, CNC de escritorio, cortadoras láser pequeñas, *pick-and-place* de bajo volumen |
| Procesamiento de cable | Alimentadores de cable y ejes de posicionamiento en máquinas de corte y pelado |
| Empaque y etiquetado | Dispensadores de etiquetas, avance de cinta, dosificadores |
| Biomédico y laboratorio | Bombas de jeringa e infusión, robots de pipeteo, posicionadores de microscopio, analizadores clínicos |
| Instrumentación | Válvulas de posicionamiento, plotters, escáneres, enfoque de cámaras |
| Comercio | Cajeros automáticos, máquinas expendedoras, impresoras de tickets |

**Por qué ahí:** cargas ligeras y conocidas, velocidades moderadas y necesidad de mover "N pasos exactos" sin pagar un sensor.

### BLDC
| Sector | Ejemplos |
|---|---|
| HVAC y ventilación | Ventiladores EC, extractores, sopladores |
| Fluidos | Bombas de agua y de químicos, compresores |
| Transporte de material | Bandas transportadoras, rodillos motorizados, AGVs |
| Herramientas | Taladros y atornilladores industriales, husillos (*spindles*) |
| Biomédico | Ventiladores mecánicos (turbina), centrífugas, bombas de sangre, fresas dentales |
| Automotriz y movilidad | Bombas de combustible y de agua, ventiladores de radiador, e-bikes, drones |

**Por qué ahí:** operación continua, eficiencia, vida larga (no tiene escobillas que se gasten) y velocidad alta.

### BLDC + encoder = servomotor
Un "servo industrial" (AC servo o PMSM) es, en esencia, un BLDC con encoder y un drive con tres lazos en cascada: corriente → velocidad → posición.

| Sector | Ejemplos |
|---|---|
| Robótica | Brazos articulados, SCARA, cobots |
| Máquina-herramienta | Ejes de centros de maquinado CNC |
| Empaque de alta velocidad | Cuchillas rotativas, llenadoras, etiquetadoras rápidas |
| Electrónica | *Pick-and-place* de alta velocidad |
| Prensas y ensamble | Prensas servo con control de fuerza y posición, atornillado con par controlado |

---

## 3. El papel del encoder

Un encoder incremental entrega dos señales en cuadratura (A y B, desfasadas 90°) y, opcionalmente, un pulso índice (Z o I) una vez por vuelta. Con A y B se sabe **cuánto** y **hacia dónde** giró la flecha. Con Z se sabe **dónde está el cero**.

El encoder de tu motor (`-2500DI`) da 2500 ciclos por vuelta. En cuadratura ×4 son **10,000 cuentas por vuelta (0.036°)**.

### 3.1 Hall vs. encoder en un BLDC

| | Sensores Hall | Encoder 2500 CPR |
|---|---|---|
| Resolución | 6 estados por vuelta eléctrica = 60°e = **30° mecánicos** (2 pares de polos) | **0.036°** mecánicos |
| Cambios por vuelta | 12 | 10,000 |
| A 10 rpm | 2 cambios por segundo: no sirve para medir velocidad | ~1,700 cuentas por segundo |
| Sirve para | Conmutación de 6 pasos (lo que hicimos) | Lazo fino de velocidad, posición y FOC |

**Qué habilita el encoder en un BLDC:**
1. **Velocidad precisa a baja velocidad.** Con Hall, abajo de ~100 rpm la medición es muy gruesa.
2. **Control de posición.** Ir a 123.4° y quedarse ahí: eso es un servo.
3. **FOC (control vectorial).** En lugar de 6 "brincos" de 60°, la corriente sigue al rotor de forma continua (senoidal). El par sale sin rizo y el motor es más silencioso y eficiente.

**Detalle que conecta con F2:** para hacer FOC, el drive necesita saber en qué ángulo eléctrico está el cero del encoder. Los servos industriales lo averiguan al arrancar con una **prueba de alineación** casi igual a la que hacemos en F2: energizan un vector, el rotor se alinea y anotan la cuenta del encoder. A eso se le llama *encoder alignment* o *phasing*.

### 3.2 Encoder en un motor a pasos

El motor a pasos no necesita encoder para girar. El encoder sirve para **cerrar el lazo** (*closed-loop stepper* o "servo híbrido"):
1. **Detecta pasos perdidos** y los corrige o da alarma. Sin encoder, el driver no se entera.
2. **Ajusta la corriente a la carga** en lugar de mandar siempre la máxima: se calienta menos y hace menos ruido.
3. **Hace *homing* con el índice** sin necesidad de un sensor de fin de carrera.

### 3.3 Otros sensores de posición, por si aparecen
| Sensor | Cuándo se usa |
|---|---|
| Encoder absoluto | Sabe la posición al encender, sin *homing*. Robots y ejes que no pueden "buscar cero" |
| Resolver | Ambientes duros (vibración, temperatura): aeroespacial, automotriz |
| Encoder magnético | Barato y robusto; muy común en BLDC pequeños y en robótica |
| *Sensorless* (back-EMF) | Sin sensor: ventiladores y bombas donde no importa la posición y se quiere ahorrar costo |

---

## 4. Dónde queda tu proyecto

```
 Motor a pasos  ──(+ encoder)──►  servo híbrido
     │
 BLDC + Hall    ◄── aquí estamos: conmutación de 6 pasos, velocidad en lazo abierto
     │
     ├─(+ lazo PI con Hall)──────►  velocidad constante           (extra E1)
     ├─(+ encoder)───────────────►  velocidad fina y posición     (extra E4)
     └─(+ encoder + FOC + shunts)►  servomotor completo           (extra E8)
```

Tu motor ya trae la opción de encoder de fábrica (`-2500DI`). Si consigues el módulo, el mismo hardware puede crecer de "driver BLDC" a "servo", siguiendo los extras E4 y E8 de `SPEC.md` §8.
