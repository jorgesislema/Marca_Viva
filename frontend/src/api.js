// Cliente HTTP minimalista para la API de MarcaViva.
// Todos los textos de error salen del i18n (P10): nunca rutas ni claves.

import es from './i18n/es.json'
import en from './i18n/en.json'

const TRADUCCIONES = { es, en }

export function cargarTraducciones(idioma) {
  return TRADUCCIONES[idioma] || TRADUCCIONES.es
}

export async function api(method, ruta, cuerpo) {
  const opciones = {
    method,
    headers: { 'Content-Type': 'application/json' },
  }
  if (cuerpo !== undefined) {
    opciones.body = JSON.stringify(cuerpo)
  }
  const respuesta = await fetch(ruta, opciones)
  let datos = null
  try {
    datos = await respuesta.json()
  } catch {
    datos = null
  }
  if (!respuesta.ok) {
    const mensaje = datos && datos.detail ? String(datos.detail) : 'error_generico'
    throw new Error(mensaje)
  }
  return datos
}

export const get = (ruta) => api('GET', ruta)
export const post = (ruta, cuerpo) => api('POST', ruta, cuerpo)
export const put = (ruta, cuerpo) => api('PUT', ruta, cuerpo)
export const patch = (ruta, cuerpo) => api('PATCH', ruta, cuerpo)
export const del = (ruta) => api('DELETE', ruta)
