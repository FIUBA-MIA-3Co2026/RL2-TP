# Prueba de hardware del robot (ESP32-S3)

Firmware para comprobar el cableado de la sección 5.3 del plan de navegación del robot antes de escribir el firmware real. Prueba:

- el driver TB6612FNG y los dos motores: cada rueda en cada sentido, adelante, reversa y los dos giros en el lugar;
- el sonar HC-SR04: si responde y si mide bien a dos distancias;
- los finales de carrera (paragolpes) y el pulsador de parada: si se detectan, si están cruzados y cuánto rebotan;
- el divisor del pack en el GPIO 10, con calibración contra el multímetro.

Todo se maneja por la consola serie del USB nativo. `todo` corre la prueba guiada y termina con un resumen de OK y fallas; cada falla dice qué revisar.

## Pines

Son los de la tabla de la sección 5.3 (DevKitC-1 N16R8). Están en `include/hw.h`.

| Función | GPIO | Va a |
|---|---|---|
| PWM motor izquierdo | 4 | PWMA |
| Sentido motor izquierdo | 5 / 6 | AIN2 / AIN1 |
| Habilitación del driver | 7 | STBY (10 kΩ a GND) |
| Sentido motor derecho | 15 / 16 | BIN1 / BIN2 |
| PWM motor derecho | 17 | PWMB |
| Disparo del sonar | 18 | TRIG |
| Eco del sonar | 8 | ECHO, por el divisor 1k / 2k |
| Tensión del pack | 10 | divisor 100k / 33k con 100 nF |
| Paragolpe izquierdo | 11 | contacto a GND |
| Paragolpe derecho | 12 | contacto a GND |
| Pulsador de parada | 13 | contacto a GND |

## Compilar y cargar

Hace falta [PlatformIO](https://platformio.org/) (`pip install platformio`). Con la placa conectada por el puerto **USB** (el nativo, no el "COM"):

```
cd firmware/prueba_hw
pio run -t upload          # si elige mal el puerto: --upload-port COM7
pio device monitor         # para salir: Ctrl+C
```

Si `pio` falla con `HTTPClientError` al bajar paquetes, puede ser un antivirus que intercepta HTTPS (Norton, por ejemplo): Python no confía en su certificado. Se arregla pasándole en `REQUESTS_CA_BUNDLE` un bundle que sume el certificado del antivirus a los de `certifi`.

Si la placa no entra en modo de carga: mantener BOOT, apretar y soltar RESET, soltar BOOT, y volver a cargar.

## Seguridad

- STBY arranca en 0, y tiene además el pull-down de 10 kΩ: los motores no se mueven al encender ni al resetear.
- Los motores solo se habilitan durante una prueba. Un temporizador de hardware los corta aunque el lazo se cuelgue.
- Cualquier tecla, un paragolpe que se activa o el pulsador de parada cortan el movimiento. El pulsador baja STBY desde la interrupción.
- El ciclo útil se limita a 6 V medios sobre la tensión medida del pack. Si no hay lectura del pack, asume 8,4 V, el caso con menos PWM.
- Si el pack está por debajo de 6,6 V, no habilita los motores.
- Al arrancar informa si el último reinicio fue por brownout o si ocurrió con los motores en marcha.

**Para las pruebas de motores, el robot va con las ruedas en el aire.** La única prueba en el piso es la de primitivas, que es opcional y pide confirmación.

## Prueba guiada (`todo`)

Sigue el orden de la puesta en marcha de la sección 5.3:

1. **Batería.** Lee el GPIO 10 y pide la tensión del multímetro para calibrar el divisor. La corrección queda guardada.
2. **Sonar.** Diez disparos para ver si responde, y distingue tres fallas de cableado: no responde (ECHO nunca sube), eco trabado en alto, o respuestas intermitentes. Después mide una superficie a unos 20 cm, pide la distancia real con regla, y vuelve a medir a unos 50 cm para comprobar que la lectura sigue al objeto.
3. **Finales de carrera y pulsador.** Pide presionar cada uno y detecta si no responde, si está cruzado con otro, si está cableado como NC o si queda trabado. Informa los rebotes.
4. **Motores.** Mueve cada rueda en cada sentido durante 1 s y pregunta qué rueda giró y hacia dónde. Con eso diagnostica:
   - rueda al revés: invierte el sentido en firmware y lo guarda (o se intercambian AO1 y AO2, o BO1 y BO2);
   - giró la otra rueda: canales A y B cruzados;
   - no giró: pack, VM, STBY, PWM o zona muerta.

   Después prueba adelante, reversa, giro a la izquierda y giro a la derecha, y mide la caída del pack con los motores en marcha. Al final ofrece correr las cinco primitivas del plan con el robot en el piso.
5. **Resumen** con el estado de cada ítem y la configuración final.

Cada parte se puede repetir sola: `guia bat`, `guia sonar`, `guia sw`, `guia mot`.

## Comandos sueltos

| Comando | Qué hace |
|---|---|
| `ad [ms]` / `at [ms]` | adelante / reversa (1000 ms por defecto) |
| `gi [ms]` / `gd [ms]` | giro en el lugar a la izquierda / derecha |
| `mi+` `mi-` `md+` `md-` `[ms]` | un motor solo, en un sentido |
| `prim av\|al\|gi\|gd\|re` | una primitiva del plan con su duración estimada, y el sonar después de frenar |
| `zona izq\|der` | zona muerta: sube el PWM y se aprieta Enter cuando la rueda arranca |
| `vel <10-100>` | velocidad de las pruebas, en % del techo de 6 V |
| `inv izq\|der` | invierte el sentido de un motor en firmware |
| `pwmhz <hz>` | frecuencia del PWM; la sección 5.3 sugiere probar 1-5 kHz si con PWM bajo los motores pierden fuerza |
| `sonar [n]` | n disparos con mediana, mínimo, máximo y desvío |
| `vivo` | sonar continuo con una barra, para pasar la mano por delante |
| `sw` | estado de los finales de carrera y del pulsador, en vivo |
| `bat` / `cal <V>` | tensión del pack / calibración con el multímetro |
| `info` | chip, PSRAM, último reinicio, pines y estado de las entradas |
| `stop` | apaga el driver |

La configuración (`inv`, `vel`, `pwmhz` y la calibración del pack) queda en la NVS de la placa y sobrevive a los reinicios. Los valores finales se pasan al config del firmware real.

## Límites

- Las duraciones de las primitivas son las estimadas en la tabla de la sección 7.2 del plan (300, 1000, 350, 350 y 400 ms). Las reales salen de los ensayos S1 y S3 con la cámara.
- Sin encoders, "giró bien" lo decide quien mira la rueda. El firmware solo verifica lo eléctrico.
- La caída del pack se mide con un promedio móvil del ADC durante el PWM. Sirve para detectar una mala conexión, no como medición precisa.
- No prueba la parte de WiFi, la cámara ni la pose.
