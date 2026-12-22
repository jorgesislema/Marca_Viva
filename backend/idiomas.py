"""Textos fijos de MarcaViva (ES / EN).

Regla P00-10: ningun texto de pantalla escrito a mano en el codigo. Todo
mensaje que ve el usuario sale de aqui. `t(clave, idioma)` devuelve el texto
en el idioma pedido y cae a ES si falta.
"""

from __future__ import annotations

# Mensajes fijos del gobernador de gasto (P02).
MENSAJES: dict[str, dict[str, str]] = {
    "es": {
        "video_agotado": "Se acabaron los creditos de video. Puedes seguir con imagenes.",
        "necesita_aprobacion": "Este paso cuesta dinero real. Necesita tu aprobacion.",
        "tope_gasto": "Llegaste al tope de gasto de hoy.",
        "error_generico": "El proveedor no pudo completar el paso.",
        # P03: boveda de activos.
        "ancla_inmutable": "El ancla no se puede reemplazar. Se registro el intento.",
        "permiso_persona": "Se necesita permiso escrito de la persona para guardar esta foto.",
        "vista_sin_ancla": "Primero hay que guardar el ancla del personaje.",
        # P04: agente explorador de tendencias.
        "ideas_encontradas": "Hoy encontre {n} ideas para tu marca. Elige cuales producimos.",
        "sin_ideas": "No hay ideas nuevas hoy. Es mejor no inventar.",
        "brief_sin_fuente": "El brief no lleva fuente, fecha o enlace. Se descarta.",
        # P05: agente redactor diario.
        "faltan_datos": "Faltan datos en tu texto. Revisa lo marcado.",
        "gancho_repetido": "Esta publicacion se parece mucho a las ultimas. Cambia el gancho.",
        "sin_datos_hora": "sin datos aun",
        "marcador_completar": "[COMPLETAR: {dato}]",
        # P06: agente reutilizador de contenido.
        "reutilizada": "Ya tienes esta version. La reuse sin costo.",
        "muchas_copias": "Esto parece muchas copias iguales. Mejor deja pocas y buenas.",
        "pieza_no_aprobada": "La pieza no esta aprobada. Solo se reutiliza contenido aprobado.",
        "pieza_no_encontrada": "Pieza no encontrada para esta marca.",
        # P07: asistente de comentarios.
        "comentario_riesgo": "Este comentario necesita a una persona. No escribi respuesta.",
        "respuesta_copiada": "Respuesta copiada. Pegala en tu red.",
        "respuesta_elogio": "Gracias por tu comentario, {autor}. En {nombre} nos alegra mucho leer esto.",
        "respuesta_pregunta": "Gracias por preguntar, {autor}. {frase} ¡Te esperamos en {nombre}!",
        "respuesta_pregunta_generica": "Para responderte mejor, cuéntanos qué te gustaría saber de {nombre}.",
        "respuesta_queja": "Sentimos mucho lo ocurrido, {autor}. Queremos ayudarte: escríbenos por mensaje privado con el número de tu pedido y lo revisamos.",
        # P08: produccion de secuencia y video.
        "no_mantener_personaje": "No logre mantener al personaje. Necesito tu ayuda.",
        "corrijo_toma": "La toma {n} cambio la {rasgo}. La corrijo (intento {i} de {max}).",
        "video_creditos": "Creditos de video: {x} de {max}.",
        "costo_estimado": "Costo estimado: ${c}.",
        "costo_real": "Costo real: ${c}.",
        "secuencia_lista": "Tu secuencia esta lista para revisar en Puerta 2.",
        "video_listo": "Video listo para revisar en Puerta 3.",
        # P09: orquestador y puertas de aprobacion.
        "cosas_por_aprobar": "Tienes {n} cosas por aprobar.",
        "idea_vencio": "Esta idea vencio. Ya no esta de moda.",
        "puerta_1_pregunta": "Estas ideas encajan con tu marca. Cuales producimos?",
        "puerta_2_pregunta": "Asi se ve tu personaje. Aprobado?",
        "puerta_3_pregunta": "Lo exportamos ahora o lo programamos?",
        "lote_aprobado": "Aprobaste {n} de {m} en la Puerta {p}.",
        "rechazo_motivo": "Rechazaste por: {motivo}.",
        "recordatorio_puerta": "Sigue pendiente tu decision en la Puerta {p}.",
        "paquete_exportado": "Paquete exportado. No se publico en redes.",
        "historial_orquestador": "El orquestador armo un plan con {n} pasos.",
        # P11: conectores de red (preparacion de la V2).
        "no_disponible_v1": "No disponible en V1. Llega en la V2.",
        "pub_no_encontrada": "No se encontro la publicacion.",
        "pub_no_aprobada": "La publicacion no esta aprobada en Puerta 3.",
        "pub_sin_ia": "Falta definir si se hizo con IA.",
        "conector_desconocido": "Conector desconocido.",
        "verificar_v2_real": "VERIFICAR contra la documentacion oficial antes de habilitar esta red.",
        "sin_credenciales_v2": "Sin credenciales de esta red en .env. Se puede conectar solo en modo simulado.",
        "sin_redirect_uri": "Falta MARCAVIVA_REDIRECT_URI en .env (la URL registrada en la plataforma).",
        # P12: seguridad, privacidad y cumplimiento.
        "archivo_no_imagen": "El archivo debe ser una imagen (png, jpg o webp).",
        "archivo_muy_grande": "El archivo es demasiado grande.",
        "csv_vacio_o_invalido": "El CSV no tiene filas con texto.",
        "respuesta_tocaba_prohibido": "La respuesta tocaba un tema prohibido para la marca.",
        "aporte_propio": "Si esto se repite mucho, aporta tu guion, voz o edicion para diferenciarlo.",
        "datos_borrados": "Se borraron los datos de esta marca.",
    },
    "en": {
        "video_agotado": "Video credits are used up. You can keep working with images.",
        "necesita_aprobacion": "This step costs real money. It needs your approval.",
        "tope_gasto": "You reached today's spending limit.",
        "error_generico": "The provider could not complete the step.",
        # P03: brand asset vault.
        "ancla_inmutable": "The anchor cannot be replaced. The attempt was logged.",
        "permiso_persona": "Written permission from the person is required to save this photo.",
        "vista_sin_ancla": "Save the character anchor first.",
        # P04: trend explorer agent.
        "ideas_encontradas": "I found {n} ideas for your brand today. Pick which ones to produce.",
        "sin_ideas": "No new ideas today. Better not to make things up.",
        "brief_sin_fuente": "The brief lacks source, date or link. It is discarded.",
        # P05: daily writer agent.
        "faltan_datos": "Your text is missing details. Check the marked parts.",
        "gancho_repetido": "This post looks a lot like your last ones. Change the hook.",
        "sin_datos_hora": "no data yet",
        "marcador_completar": "[COMPLETE: {dato}]",
        # P06: content reuser agent.
        "reutilizada": "You already have this version. I reused it at no cost.",
        "muchas_copias": "This looks like many identical copies. Keep fewer, better ones.",
        "pieza_no_aprobada": "The piece is not approved. Only approved content is reused.",
        "pieza_no_encontrada": "Piece not found for this brand.",
        # P07: comments assistant.
        "comentario_riesgo": "This comment needs a person. I did not write a reply.",
        "respuesta_copiada": "Reply copied. Paste it in your network.",
        "respuesta_elogio": "Thanks for your comment, {autor}. At {nombre} it means a lot to us.",
        "respuesta_pregunta": "Thanks for asking, {autor}. {frase} We look forward to seeing you at {nombre}!",
        "respuesta_pregunta_generica": "To answer you better, tell us what you would like to know about {nombre}.",
        "respuesta_queja": "We are sorry about what happened, {autor}. We want to help: write to us in private with your order number and we will review it.",
        # P08: sequence and video production.
        "no_mantener_personaje": "I could not keep the character consistent. I need your help.",
        "corrijo_toma": "Shot {n} changed the {rasgo}. Fixing it (try {i} of {max}).",
        "video_creditos": "Video credits: {x} of {max}.",
        "costo_estimado": "Estimated cost: ${c}.",
        "costo_real": "Actual cost: ${c}.",
        "secuencia_lista": "Your sequence is ready to review at Gate 2.",
        "video_listo": "Video ready to review at Gate 3.",
        # P09: orchestrator and approval gates.
        "cosas_por_aprobar": "You have {n} things to approve.",
        "idea_vencio": "This idea expired. It is no longer trending.",
        "puerta_1_pregunta": "Do these ideas fit your brand? Which ones do we produce?",
        "puerta_2_pregunta": "This is how your character looks. Approved?",
        "puerta_3_pregunta": "Do we export it now or schedule it?",
        "lote_aprobado": "You approved {n} of {m} at Gate {p}.",
        "rechazo_motivo": "Rejected because: {motivo}.",
        "recordatorio_puerta": "Your decision at Gate {p} is still pending.",
        "paquete_exportado": "Package exported. Not published on social networks.",
        "historial_orquestador": "The orchestrator built a plan with {n} steps.",
        # P11: network connectors (V2 preparation).
        "no_disponible_v1": "Not available in V1. Coming in V2.",
        "pub_no_encontrada": "Post not found.",
        "pub_no_aprobada": "The post is not approved at Gate 3.",
        "pub_sin_ia": "You must define whether it was made with AI.",
        "conector_desconocido": "Unknown connector.",
        "verificar_v2_real": "VERIFY against the official documentation before enabling this network.",
        "sin_credenciales_v2": "No credentials for this network in .env. It can only connect in simulated mode.",
        "sin_redirect_uri": "Missing MARCAVIVA_REDIRECT_URI in .env (the URI registered with the platform).",
        # P12: security, privacy and compliance.
        "archivo_no_imagen": "The file must be an image (png, jpg or webp).",
        "archivo_muy_grande": "The file is too large.",
        "csv_vacio_o_invalido": "The CSV has no rows with text.",
        "respuesta_tocaba_prohibido": "The reply touched a topic forbidden for the brand.",
        "aporte_propio": "If this keeps repeating, add your own script, voice or edit to set it apart.",
        "datos_borrados": "This brand's data was deleted.",
    },
}


def t(clave: str, idioma: str = "es") -> str:
    """Texto fijo para una clave, en el idioma pedido (cae a ES)."""
    tabla = MENSAJES.get(idioma, MENSAJES["es"])
    return tabla.get(clave, MENSAJES["es"].get(clave, clave))
