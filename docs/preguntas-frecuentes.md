# Preguntas frecuentes

[← Volver al inicio](../README.md)

### ¿Incluye el juego?
No. Necesitas tu propia copia de PC Basket 4.5. El parche solo contiene las diferencias respecto a los archivos originales y no sirve sin ellos.

### ¿Dónde consigo el juego?
Este proyecto no distribuye el juego ni enlaza a copias. Usa una copia original que tengas.

### ¿Funciona con mis partidas guardadas?
Las ligas que ya tenías siguen con los equipos de 1996, porque cada partida guarda su propia copia de los datos. Para jugar con las plantillas nuevas, empieza una liga nueva.

### ¿Puedo deshacer la instalación?
Sí. Pulsa **Restaurar copia de seguridad** en el editor, o recupera a mano los archivos `.BAK`. Los detalles están en [Instalación](instalacion.md#volver-al-juego-original).

### ¿Puedo seguir editando después de instalar la actualización?
Sí. El editor abre la base de datos actualizada y puedes cambiar lo que quieras. Ten en cuenta que **Restaurar** vuelve a los archivos de 1996, no a la actualización. Para recuperarla, restaura y vuelve a instalar.

### ¿Por qué no puedo añadir más jugadores a un equipo?
El juego espera exactamente el mismo número de jugadores por equipo que tenía en 1996. Si cambia, se descolocan todos los equipos que vienen detrás en el archivo. Para fichar a alguien, sustituye a otro jugador.

### ¿Por qué falta un jugador en la plantilla de un equipo europeo?
Por la misma razón: algunos equipos tenían 9 o 10 jugadores en 1996, así que de la plantilla actual entran solo los más importantes.

### ¿Por qué un equipo de 12 jugadores empieza la liga con 11?
El modo mánager empieza la liga con 11 jugadores por equipo para dejar un hueco libre para fichar; también lo hacía con los datos de 1996. El que se queda fuera es el 12.º de la plantilla, así que la actualización coloca ahí al suplente más flojo.

### ¿Por qué los jugadores no tienen foto?
Por respeto a los derechos de imagen, la actualización no incluye fotografías de los jugadores y sus retratos salen en negro. Puedes poner los tuyos desde la ficha del jugador, en la pestaña **Retrato** (ver la [guía del editor](guia-del-editor.md#retrato)).

### ¿Qué logros hay y cómo se consiguen?
Hay 16. La lista completa está en la [guía del editor](guia-del-editor.md#lista-de-logros-16). Los de triples y tapones en un partido solo cuentan si juegas tú el partido con RetroArch y DOSBox Pure.

### El aviso de los logros no sale encima del juego
Pasa con RetroArch a pantalla completa en tarjetas NVIDIA. El editor se ofrece a activar los *comandos de red* de RetroArch para que sea RetroArch quien muestre el logro dentro del juego. Los detalles están en la [guía del editor](guia-del-editor.md#logros).

### El juego se cuelga cuando un jugador anota o hace falta
Suele ser una letra que el juego no tiene en el nombre del jugador, como una mayúscula con tilde (*Á*). Se cuelga al mostrar su ficha con foto. El editor ya no deja guardar esas letras: abre el equipo, revisa los nombres y guarda.

### Un nombre sale sin tildes o con letras raras
El juego solo tiene las letras de los datos de 1996: sin tilde, *á é í ó ú*, *ñ* y *ç*. Los nombres con *Á*, *ü*, *ć*, *š* y letras parecidas se guardan sin el signo. El marcador tampoco muestra bien las tildes, así que allí se usan mayúsculas sin ellas.

### ¿Se actualizarán las plantillas durante la temporada?
Los scripts de la carpeta [`plantillas/`](../plantillas/LEEME.md) permiten volver a descargar los datos y generar un parche nuevo. Las nuevas versiones se publicarán en [Releases](https://github.com/bodickerdev/pcbasketeditor/releases).

### ¿Funciona en Mac o Linux?
El `.exe` es solo para Windows. El código fuente es Python y Tkinter, así que debería funcionar en Mac y Linux con `python editor.py`, pero no se ha probado.

### He encontrado un error
Abre una [issue](https://github.com/bodickerdev/pcbasketeditor/issues) e indica el equipo o jugador afectado y, si puedes, una captura de pantalla.
