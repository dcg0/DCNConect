# DCNConect
herramientas  conexión con CNC para enviar codigo se necesita adaptador cable serial
![DCNConect](dcnconect-logo.png)


![DCNConect](dcnconect-logo.png)

# DCNConect

> Herramienta de comunicación por puerto serial para máquinas CNC Fadal

---

## Descripción

DCNConect es una aplicación diseñada para enviar programas CNC a través de conexión serial RS-232 a máquinas Fadal VMC-4020 y modelos compatibles.

## Características

- Detección automática de puertos seriales
- Selección manual de puerto (COM en Windows, /dev/ttyUSBx en Linux)
- Múltiples velocidades de comunicación: 9600, 19200, 38400 bps
- Configuración automática: 7 bits, paridad par, 1 bit de parada, XON/XOFF
- Modo de prueba para verificar la interfaz sin conexión real
- Compatible con Windows, Linux y Raspberry Pi

## Instalación

1. Descarga la última versión desde la página de [Lanzamientos](../../releases)
2. Conecta tu adaptador USB-RS232 al equipo
3. Abre DCNConect y configura los parámetros de comunicación

## Uso

1. Selecciona el puerto de comunicación
2. Configura la velocidad en baudios igual a la de tu máquina
3. Conecta y espera el mensaje **CNC CONECTADO**
4. Selecciona tu programa y pulsa **ENVIAR DATOS**

## Requisitos

- Adaptador USB a RS-232
- Cable serial nulo módem (apropiado para Fadal)
- En Linux: usuario en el grupo `dialout`

## Documentación

Guía completa de conexión: [dcnconect.html](https://dcg0.github.io/El-laboratorio/dcnconect.html)

---

**DC Laboratory** — Código abierto · Innovación constante

# DCNConect

> Herramienta de comunicación por puerto serial para máquinas CNC Fadal

---

## Descripción

DCNConect es una aplicación diseñada para enviar programas CNC a través de conexión serial RS-232 a máquinas Fadal VMC-4020 y modelos compatibles.

## Características

- Detección automática de puertos seriales
- Selección manual de puerto (COM en Windows, /dev/ttyUSBx en Linux)
- Múltiples velocidades de comunicación: 9600, 19200, 38400 bps
- Configuración automática: 7 bits, paridad par, 1 bit de parada, XON/XOFF
- Modo de prueba para verificar la interfaz sin conexión real
- Compatible con Windows, Linux y Raspberry Pi

## Instalación

1. Descarga la última versión desde la página de [Lanzamientos](../../releases)
2. Conecta tu adaptador USB-RS232 al equipo
3. Abre DCNConect y configura los parámetros de comunicación

## Uso

1. Selecciona el puerto de comunicación
2. Configura la velocidad en baudios igual a la de tu máquina
3. Conecta y espera el mensaje **CNC CONECTADO**
4. Selecciona tu programa y pulsa **ENVIAR DATOS**

## Requisitos

- Adaptador USB a RS-232
- Cable serial nulo módem (apropiado para Fadal)
- En Linux: usuario en el grupo `dialout`

## Documentación

Guía completa de conexión: [dcnconect.html](https://dcg0.github.io/El-laboratorio/dcnconect.html)

---

**DC Laboratory** — Código abierto · Innovación constante
