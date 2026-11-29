import createClient from 'openapi-fetch'
import type { components, paths } from './schema'

type S = components['schemas']
export type Ich = S['Ich']
export type Stammdaten = S['StammdatenDaten']
export type Organisation = S['OrganisationDaten']
export type OrganisationEingabe = S['OrganisationEingabe']
export type OrganisationTyp = S['OrganisationTyp']
export type Auftrag = S['AuftragDaten']
export type AuftragEingabe = S['AuftragEingabe']
export type AuftragZeile = S['AuftragZeile']
export type AuftragStatus = S['AuftragStatus']
export type AngehoerigerEingabe = S['AngehoerigerEingabe']
export type Geschlecht = S['Geschlecht']
export type Rechnung = S['RechnungDaten']
export type Rechnungsvorschau = S['Rechnungsvorschau']
export type Versand = S['Versand']
export type Bereit = S['Bereit']
export type VersandUebersicht = S['Uebersicht']
export type MailDaten = S['MailDaten']
export type MailEingabe = S['MailEingabe']
export type ActualEingabe = S['ActualEingabe']
export type ActualDaten = S['ActualDaten']
export type AuszugZeile = S['AuszugZeile']
export type Uebernahme = S['Uebernahme']
export type AnfrageInstitut = S['AnfrageInstitut']
export type OffenePosten = S['OffenePosten']
export type Posten = S['Posten']
export type MahnungStand = S['MahnungStand']
export type Startseite = S['Startseite']

export const api = createClient<paths>({ baseUrl: '' })

// Pflicht-Header für schreibende Anfragen (CSRF-Schutz, siehe docs/adr/0003).
api.use({
  onRequest({ request }) {
    request.headers.set('X-Requested-With', 'thanato')
    return request
  },
})
