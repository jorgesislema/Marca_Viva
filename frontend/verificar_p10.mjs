// Verificacion visual del frontend (P10): capturas a 360/768/1280 px,
// cambio de tema/idioma sin perder lo escrito y aprobacion por teclado.
import { chromium } from 'playwright'
import { mkdirSync } from 'fs'

const BASE = process.argv[2] || 'http://127.0.0.1:5173'
const SALIDA = 'C:/Users/jrgsi/AppData/Local/Temp/opencode/p10_capturas'
mkdirSync(SALIDA, { recursive: true })

const navegador = await chromium.launch()
const resultados = []

// 1) Pantallas a los tres anchos.
for (const [nombre, ancho] of [['inicio_360', 360], ['inicio_768', 768], ['inicio_1280', 1280]]) {
  const pagina = await navegador.newPage({ viewport: { width: ancho, height: 900 } })
  await pagina.goto(BASE + '/', { waitUntil: 'networkidle' })
  await pagina.waitForTimeout(600)
  await pagina.screenshot({ path: `${SALIDA}/${nombre}.png`, fullPage: true })
  await pagina.close()
  resultados.push(`captura ${nombre}`)
}

// 2) Tendencias (Puerta 1) con ideas pendientes.
const p = await navegador.newPage({ viewport: { width: 1280, height: 900 } })
await p.goto(BASE + '/tendencias', { waitUntil: 'networkidle' })
await p.waitForTimeout(800)
await p.screenshot({ path: `${SALIDA}/tendencias.png`, fullPage: true })
resultados.push('captura tendencias')

// 3) Aprobar una idea con TECLADO (sin mouse): Tab hasta el boton, Enter.
const botones = p.locator('button:has-text("Aprobar")')
const n = await botones.count()
if (n > 0) {
  await botones.first().focus()
  await p.keyboard.press('Enter')
  await p.waitForTimeout(700)
  const aprobado = await p.locator('text=/aprobaste|aprobados/i').count()
  resultados.push(`teclado aprueba idea: ${aprobado > 0 ? 'OK' : 'FALLO'}`)
  await p.screenshot({ path: `${SALIDA}/tendencias_aprobada.png`, fullPage: true })
} else {
  resultados.push('teclado aprueba idea: SIN BOTONES')
}
await p.close()

// 4) Cambiar tema (oscuro) e idioma (EN) sin perder lo escrito.
const p2 = await navegador.newPage({ viewport: { width: 1280, height: 900 } })
await p2.goto(BASE + '/marcas', { waitUntil: 'networkidle' })
await p2.waitForTimeout(400)
await p2.getByRole('button', { name: /Crear/i }).first().click()
await p2.waitForTimeout(300)
const inputNombre = p2.locator('input').first()
await inputNombre.fill('Cafe de prueba')
const escrito = await inputNombre.inputValue()
// Tema oscuro (selector correcto).
await p2.locator('select[aria-label="Sistema"]').first().selectOption('oscuro')
await p2.waitForTimeout(300)
const esOscuro = await p2.evaluate(() => document.documentElement.classList.contains('oscuro'))
resultados.push(`tema oscuro aplica: ${esOscuro ? 'OK' : 'FALLO'}`)
resultados.push(`tema conserva texto: ${(await inputNombre.inputValue()) === escrito ? 'OK' : 'FALLO'}`)
// Idioma EN.
await p2.locator('select[aria-label="Idioma"]').first().selectOption('en')
await p2.waitForTimeout(300)
resultados.push(`idioma conserva texto: ${(await inputNombre.inputValue()) === escrito ? 'OK' : 'FALLO'}`)
await p2.screenshot({ path: `${SALIDA}/marcas_oscuro_en.png`, fullPage: true })
await p2.close()

await navegador.close()
console.log(resultados.join('\n'))
console.log('CAPTURAS EN:', SALIDA)
