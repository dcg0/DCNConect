# DCNConect
🔗https://dcg0.github.io/DCNConect/
Herramienta multiplataforma para enviar programas CNC a máquinas Fadal mediante RS-232.

![Logo DCNConect](dcnconect-logo.png)

## Página oficial

Abre la documentación y descarga el instalador desde [DCNConect](https://dcg0.github.io/DCNConect/).

## Funciones

- Detección automática y selección manual de puertos.
- Windows: puertos `COM`.
- Linux y Raspberry Pi: dispositivos `/dev/ttyUSBx` y `/dev/ttyACMx`.
- Velocidades de 9600, 19200 y 38400 baudios.
- Comunicación 7E1 con XON/XOFF.
- Modo prueba sin transmisión real.
- Vista previa, 30 carpetas e historial de envíos.

## Descarga

El paquete [DCNConect.zip](DCNConect.zip) incluye la aplicación, instaladores para Windows y Linux y la guía paso a paso.

La compilación Windows se genera automáticamente como **EXE para Windows** desde GitHub Actions.

## Configuración

La versión actual usa conexión serial RS-232. La conexión de red TCP/IP todavía no está implementada.

Se necesita un adaptador USB-RS232, un cable apropiado para la máquina Fadal y, en Linux, permiso para el grupo `dialout`.

## Licencia y contacto

Proyecto de DC Laboratory. Consulta la [página de instalación](dcnconect.html) para los pasos completos.
🔗https://dcg0.github.io/DCNConect/
> **Nota:** el `.gitignore` de este repositorio sigue el estándar universal de DC-LAB, adaptado a este proyecto conservando sus reglas específicas.
