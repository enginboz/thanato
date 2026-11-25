import createClient from 'openapi-fetch'
import type { components, paths } from './schema'

export type Ich = components['schemas']['Ich']
export type Stammdaten = components['schemas']['StammdatenDaten']

export const api = createClient<paths>({ baseUrl: '' })

// Pflicht-Header für schreibende Anfragen (CSRF-Schutz, siehe docs/adr/0003).
api.use({
  onRequest({ request }) {
    request.headers.set('X-Requested-With', 'thanato')
    return request
  },
})
