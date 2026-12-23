// Sobe o servidor simulado e o site juntos, em um só terminal.
import { createServer } from 'vite'
import './servidor.mjs'

process.env.API_ALVO = 'http://localhost:8020'
const site = await createServer()
await site.listen()
site.printUrls()
