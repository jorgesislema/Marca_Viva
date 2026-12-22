// Estado global de MarcaViva (P10): tema, idioma y marca activa.
// Tema e idioma se recuerdan en localStorage. Ningun texto fijo en pantallas:
// todo sale de i18n.

import { createContext, useContext, useEffect, useMemo, useState } from 'react'
import { cargarTraducciones } from './api.js'

const Contexto = createContext(null)

function temaInicial() {
  return localStorage.getItem('mv_tema') || 'sistema'
}

function idiomaInicial() {
  return localStorage.getItem('mv_idioma') || 'es'
}

function marcaInicial() {
  try {
    return JSON.parse(localStorage.getItem('mv_marca') || 'null')
  } catch {
    return null
  }
}

function resolverTema(tema) {
  if (tema === 'sistema') {
    return window.matchMedia('(prefers-color-scheme: dark)').matches ? 'oscuro' : 'claro'
  }
  return tema
}

export function AppProvider({ children }) {
  const [tema, setTema] = useState(temaInicial)
  const [idioma, setIdioma] = useState(idiomaInicial)
  const [marca, setMarca] = useState(marcaInicial)

  useEffect(() => {
    localStorage.setItem('mv_tema', tema)
    const aplicado = resolverTema(tema)
    document.documentElement.classList.remove('claro', 'oscuro')
    document.documentElement.classList.add(aplicado)
    document.documentElement.lang = idioma
  }, [tema, idioma])

  useEffect(() => {
    localStorage.setItem('mv_idioma', idioma)
  }, [idioma])

  useEffect(() => {
    if (marca) {
      localStorage.setItem('mv_marca', JSON.stringify(marca))
    }
  }, [marca])

  const valor = useMemo(
    () => ({
      tema,
      setTema,
      idioma,
      setIdioma,
      marca,
      setMarca,
      t: cargarTraducciones(idioma),
      es: (clave) => (cargarTraducciones(idioma)[clave] ?? cargarTraducciones('es')[clave] ?? clave),
    }),
    [tema, idioma, marca],
  )

  return <Contexto.Provider value={valor}>{children}</Contexto.Provider>
}

export function useApp() {
  return useContext(Contexto)
}
