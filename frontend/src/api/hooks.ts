import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import {
  api,
  type ActualEingabe,
  type Uebernahme,
  type MailEingabe,
  type AuftragEingabe,
  type AuftragStatus,
  type OrganisationEingabe,
  type OrganisationTyp,
  type Stammdaten,
} from './client'

export const schluessel = {
  ich: ['ich'] as const,
  stammdaten: ['stammdaten'] as const,
  organisationen: ['organisationen'] as const,
  auftraege: ['auftraege'] as const,
  auftrag: (id: string) => ['auftraege', id] as const,
  vorschau: (id: string) => ['auftraege', id, 'vorschau'] as const,
}

// --- System --------------------------------------------------------------------------------

/** Version, Lizenz und Quellcode der Instanz (für den Hinweis im Fuß, AGPL § 13). */
export function useInfo() {
  return useQuery({
    queryKey: ['info'] as const,
    queryFn: async () => {
      const { data } = await api.GET('/api/info')
      if (!data) throw new Error('Info konnte nicht geladen werden')
      return data
    },
    staleTime: Infinity,
  })
}

// --- Anmeldung -----------------------------------------------------------------------------

export function useIch() {
  return useQuery({
    queryKey: schluessel.ich,
    queryFn: async () => {
      const { data, response } = await api.GET('/api/auth/ich')
      if (response.status === 401) return null
      if (!data) throw new Error('Benutzer konnte nicht geladen werden')
      return data
    },
    staleTime: 5 * 60_000,
  })
}

export function useLogin() {
  const client = useQueryClient()
  return useMutation({
    mutationFn: async (eingabe: { email: string; passwort: string }) => {
      const { data, error } = await api.POST('/api/auth/login', { body: eingabe })
      if (error) throw error
      return data
    },
    onSuccess: (ich) => client.setQueryData(schluessel.ich, ich),
  })
}

export function useLogout() {
  const client = useQueryClient()
  return useMutation({
    mutationFn: async () => {
      await api.POST('/api/auth/logout')
    },
    onSuccess: () => {
      client.clear()
      client.setQueryData(schluessel.ich, null)
    },
  })
}

// --- Stammdaten ----------------------------------------------------------------------------

export function useStammdaten() {
  return useQuery({
    queryKey: schluessel.stammdaten,
    queryFn: async () => {
      const { data, error } = await api.GET('/api/stammdaten')
      if (error) throw error
      return data ?? null
    },
  })
}

export function useStammdatenSpeichern() {
  const client = useQueryClient()
  return useMutation({
    mutationFn: async (eingabe: Stammdaten) => {
      const { data, error } = await api.PUT('/api/stammdaten', { body: eingabe })
      if (error) throw error
      return data
    },
    onSuccess: (gespeichert) => {
      client.setQueryData(schluessel.stammdaten, gespeichert)
      void client.invalidateQueries({ queryKey: schluessel.auftraege })
    },
  })
}

// --- Organisationen ------------------------------------------------------------------------

export function useOrganisationen(typ?: OrganisationTyp, alle = false) {
  return useQuery({
    queryKey: [...schluessel.organisationen, typ ?? 'alle', alle],
    queryFn: async () => {
      const { data, error } = await api.GET('/api/organisationen', { params: { query: { typ, alle } } })
      if (error) throw error
      return data
    },
  })
}

export function useOrganisationSpeichern() {
  const client = useQueryClient()
  return useMutation({
    mutationFn: async ({ id, eingabe }: { id?: string; eingabe: OrganisationEingabe }) => {
      const { data, error } = id
        ? await api.PUT('/api/organisationen/{oid}', { params: { path: { oid: id } }, body: eingabe })
        : await api.POST('/api/organisationen', { body: eingabe })
      if (error) throw error
      return data
    },
    onSuccess: () => client.invalidateQueries({ queryKey: schluessel.organisationen }),
  })
}

// --- Aufträge ------------------------------------------------------------------------------

/** `wiedervorlage`: nur Aufträge mit Wiedervorlage, früheste zuerst. */
export function useAuftraege(status?: AuftragStatus, suche?: string, wiedervorlage = false) {
  return useQuery({
    queryKey: [...schluessel.auftraege, 'liste', status ?? 'alle', suche ?? '', wiedervorlage],
    queryFn: async () => {
      const { data, error } = await api.GET('/api/auftraege', {
        params: { query: { status, suche: suche || undefined, wiedervorlage: wiedervorlage || undefined } },
      })
      if (error) throw error
      return data
    },
    placeholderData: keepPreviousData,
  })
}

export function useNaechsteNummer(aktiv: boolean) {
  return useQuery({
    queryKey: [...schluessel.auftraege, 'naechste-nummer'],
    queryFn: async () => {
      const { data, error } = await api.GET('/api/auftraege/naechste-nummer')
      if (error) throw error
      return data.nummer
    },
    enabled: aktiv,
    gcTime: 0,
  })
}

export function useAuftrag(id: string | undefined) {
  return useQuery({
    queryKey: schluessel.auftrag(id ?? ''),
    queryFn: async () => {
      const { data, error } = await api.GET('/api/auftraege/{aid}', { params: { path: { aid: id! } } })
      if (error) throw error
      return data
    },
    enabled: !!id,
  })
}

export function useAuftragSpeichern() {
  const client = useQueryClient()
  return useMutation({
    mutationFn: async ({ id, eingabe }: { id?: string; eingabe: AuftragEingabe }) => {
      const { data, error } = id
        ? await api.PUT('/api/auftraege/{aid}', { params: { path: { aid: id } }, body: eingabe })
        : await api.POST('/api/auftraege', { body: eingabe })
      if (error) throw error
      return data
    },
    onSuccess: (auftrag) => {
      client.setQueryData(schluessel.auftrag(auftrag.id), auftrag)
      void client.invalidateQueries({ queryKey: schluessel.auftraege })
    },
  })
}

/** Aktualisiert nach einer Aktion den Auftrag (inkl. Rechnungen, Verlauf), die Liste und die
 *  offenen Posten. */
function useAuftragNeuLaden() {
  const client = useQueryClient()
  return (auftragId: string) =>
    client
      .invalidateQueries({ queryKey: schluessel.auftrag(auftragId) })
      .then(() =>
        Promise.all([
          client.invalidateQueries({ queryKey: schluessel.auftraege }),
          client.invalidateQueries({ queryKey: offenePostenSchluessel }),
        ]),
      )
}

export const offenePostenSchluessel = ['offene-posten'] as const

/** Startseite: Zu tun und im Blick. Ohne Zwischenspeicher – sie soll beim Öffnen stimmen. */
export function useStartseite() {
  return useQuery({
    queryKey: ['startseite'] as const,
    queryFn: async () => {
      const { data, error } = await api.GET('/api/uebersicht')
      if (error) throw error
      return data
    },
    staleTime: 0,
  })
}

export function useOffenePosten() {
  return useQuery({
    queryKey: offenePostenSchluessel,
    queryFn: async () => {
      const { data, error } = await api.GET('/api/offene-posten')
      if (error) throw error
      return data
    },
  })
}

export function useFahrstreckeBerechnen() {
  const client = useQueryClient()
  return useMutation({
    mutationFn: async (id: string) => {
      const { data, error } = await api.POST('/api/auftraege/{aid}/fahrstrecke', { params: { path: { aid: id } } })
      if (error) throw error
      return data
    },
    onSuccess: (auftrag) => {
      client.setQueryData(schluessel.auftrag(auftrag.id), auftrag)
      void client.invalidateQueries({ queryKey: schluessel.vorschau(auftrag.id) })
    },
  })
}

export function useRechnungsvorschau(id: string, fahrtkosten: string | undefined, aktiv: boolean) {
  return useQuery({
    queryKey: [...schluessel.vorschau(id), fahrtkosten ?? ''],
    queryFn: async () => {
      const { data, error } = await api.GET('/api/auftraege/{aid}/rechnungsvorschau', {
        params: { path: { aid: id }, query: { fahrtkosten_abweichend: fahrtkosten || undefined } },
      })
      if (error) throw error
      return data
    },
    enabled: aktiv,
    placeholderData: keepPreviousData,
  })
}

export function useRechnungErstellen() {
  const neuLaden = useAuftragNeuLaden()
  return useMutation({
    mutationFn: async (v: { auftragId: string; rechnungsdatum: string; fahrtkosten?: string }) => {
      const { data, error } = await api.POST('/api/auftraege/{aid}/rechnungen', {
        params: { path: { aid: v.auftragId } },
        body: { rechnungsdatum: v.rechnungsdatum, fahrtkosten_abweichend: v.fahrtkosten || null },
      })
      if (error) throw error
      return data
    },
    onSuccess: (_r, v) => neuLaden(v.auftragId),
  })
}

export function useNotizHinzufuegen() {
  const neuLaden = useAuftragNeuLaden()
  return useMutation({
    mutationFn: async (v: { auftragId: string; text: string; zeitpunkt?: string }) => {
      const { data, error } = await api.POST('/api/auftraege/{aid}/notizen', {
        params: { path: { aid: v.auftragId } },
        body: { text: v.text, zeitpunkt: v.zeitpunkt || null },
      })
      if (error) throw error
      return data
    },
    // Nicht auf das Neuladen warten: Das Formular soll sofort leer sein – sonst würde eine schon
    // weitergetippte nächste Notiz nachträglich gelöscht.
    onSuccess: (_r, v) => {
      void neuLaden(v.auftragId)
    },
  })
}

export function useNotizLoeschen() {
  const neuLaden = useAuftragNeuLaden()
  return useMutation({
    mutationFn: async (v: { auftragId: string; ereignisId: string }) => {
      const { data, error } = await api.DELETE('/api/auftraege/{aid}/notizen/{eid}', {
        params: { path: { aid: v.auftragId, eid: v.ereignisId } },
      })
      if (error) throw error
      return data
    },
    onSuccess: (_r, v) => neuLaden(v.auftragId),
  })
}

export function useWiedervorlage() {
  const neuLaden = useAuftragNeuLaden()
  return useMutation({
    mutationFn: async (v: { auftragId: string; am: string | null; notiz?: string; vermerk?: string }) => {
      const { data, error } = await api.PUT('/api/auftraege/{aid}/wiedervorlage', {
        params: { path: { aid: v.auftragId } },
        body: { am: v.am, notiz: v.notiz || null, vermerk: v.vermerk || null },
      })
      if (error) throw error
      return data
    },
    onSuccess: (_r, v) => neuLaden(v.auftragId),
  })
}

export function useZahlungErfassen() {
  const client = useQueryClient()
  return useMutation({
    mutationFn: async (v: { rechnungIds: string[]; eingangAm: string; betrag: string; zahler?: string; abweichungBestaetigt: boolean }) => {
      const { data, error } = await api.POST('/api/zahlungen', {
        body: {
          rechnung_ids: v.rechnungIds,
          eingang_am: v.eingangAm,
          betrag: v.betrag,
          zahler: v.zahler || null,
          abweichung_bestaetigt: v.abweichungBestaetigt,
        },
      })
      if (error) throw error
      return data
    },
    onSuccess: () =>
      Promise.all([
        client.invalidateQueries({ queryKey: schluessel.auftraege }),
        client.invalidateQueries({ queryKey: offenePostenSchluessel }),
        client.invalidateQueries({ queryKey: ['versand'] }),
        client.invalidateQueries({ queryKey: ['zahlungen'] }),
      ]),
  })
}

export function useRechnungStornieren() {
  const neuLaden = useAuftragNeuLaden()
  return useMutation({
    mutationFn: async (v: { auftragId: string; rechnungId: string; grund: string }) => {
      const { data, error } = await api.POST('/api/rechnungen/{rid}/storno', {
        params: { path: { rid: v.rechnungId } },
        body: { grund: v.grund },
      })
      if (error) throw error
      return data
    },
    onSuccess: (_r, v) => neuLaden(v.auftragId),
  })
}

/** Nach Mahn-Aktionen ändern sich offene Posten, Versand (Druckliste) und Aufträge. */
function useMahnNeuLaden() {
  const client = useQueryClient()
  return () =>
    Promise.all([
      client.invalidateQueries({ queryKey: offenePostenSchluessel }),
      client.invalidateQueries({ queryKey: ['versand'] }),
      client.invalidateQueries({ queryKey: schluessel.auftraege }),
    ])
}

export function useMahnungenFreigeben() {
  const neuLaden = useMahnNeuLaden()
  return useMutation({
    mutationFn: async (rechnungIds: string[]) => {
      const { data, error } = await api.POST('/api/offene-posten/mahnungen', { body: { rechnung_ids: rechnungIds } })
      if (error) throw error
      return data
    },
    onSuccess: () => neuLaden(),
  })
}

export function useAusbuchen() {
  const neuLaden = useMahnNeuLaden()
  const auftragNeuLaden = useAuftragNeuLaden()
  return useMutation({
    mutationFn: async (v: { auftragId: string; rechnungId: string; grund: string }) => {
      const { data, error } = await api.POST('/api/rechnungen/{rid}/ausbuchen', {
        params: { path: { rid: v.rechnungId } },
        body: { grund: v.grund },
      })
      if (error) throw error
      return data
    },
    onSuccess: (_r, v) => Promise.all([neuLaden(), auftragNeuLaden(v.auftragId)]),
  })
}

/** Institut zahlt nicht: Rechnung stornieren, Angehörige werden Empfänger. */
export function useAnAngehoerige() {
  const client = useQueryClient()
  const auftragNeuLaden = useAuftragNeuLaden()
  return useMutation({
    mutationFn: async (v: { auftragId: string; grund: string; institutSperren: boolean }) => {
      const { data, error } = await api.POST('/api/auftraege/{aid}/an-angehoerige', {
        params: { path: { aid: v.auftragId } },
        body: { grund: v.grund.trim() || 'Institut zahlt nicht', institut_sperren: v.institutSperren },
      })
      if (error) throw error
      return data
    },
    onSuccess: (_a, v) =>
      Promise.all([
        auftragNeuLaden(v.auftragId),
        client.invalidateQueries({ queryKey: ['startseite'] }),
        client.invalidateQueries({ queryKey: ['organisationen'] }),
      ]),
  })
}

export function useMahnpause() {
  const neuLaden = useMahnNeuLaden()
  const auftragNeuLaden = useAuftragNeuLaden()
  return useMutation({
    mutationFn: async (v: { auftragId: string; rechnungId: string; pausiert: boolean; bis?: string; notiz?: string }) => {
      const { data, error } = await api.POST('/api/rechnungen/{rid}/mahnpause', {
        params: { path: { rid: v.rechnungId } },
        body: { pausiert: v.pausiert, wiedervorlage_am: v.bis ?? null, notiz: v.notiz?.trim() || null },
      })
      if (error) throw error
      return data
    },
    onSuccess: (_r, v) => Promise.all([neuLaden(), auftragNeuLaden(v.auftragId)]),
  })
}

// --- Versand -------------------------------------------------------------------------------

export const versandSchluessel = ['versand'] as const

/** Nach Versand-Aktionen ändern sich Aufträge, Liste und Versandübersicht. */
function useVersandNeuLaden() {
  const client = useQueryClient()
  return () =>
    Promise.all([
      client.invalidateQueries({ queryKey: versandSchluessel }),
      client.invalidateQueries({ queryKey: schluessel.auftraege }),
      client.invalidateQueries({ queryKey: offenePostenSchluessel }),
    ])
}

export function useVersandUebersicht() {
  return useQuery({
    queryKey: versandSchluessel,
    queryFn: async () => {
      const { data, error } = await api.GET('/api/versand')
      if (error) throw error
      return data
    },
    refetchInterval: 30_000, // geplante Versände werden vom Worker im Hintergrund erledigt
  })
}

export function useSammelFreigabe() {
  const neuLaden = useVersandNeuLaden()
  return useMutation({
    mutationFn: async (v: { auftragIds: string[]; sofort: boolean }) => {
      const { data, error } = await api.POST('/api/versand/freigeben', {
        body: { auftrag_ids: v.auftragIds, sofort: v.sofort },
      })
      if (error) throw error
      return data
    },
    onSuccess: () => neuLaden(),
  })
}

export function useAuftragFreigeben() {
  const client = useQueryClient()
  const neuLaden = useVersandNeuLaden()
  return useMutation({
    mutationFn: async (v: { auftragId: string; sofort: boolean }) => {
      const { data, error } = await api.POST('/api/auftraege/{aid}/freigabe', {
        params: { path: { aid: v.auftragId } },
        body: { sofort: v.sofort },
      })
      if (error) throw error
      return data
    },
    onSuccess: (auftrag) => {
      client.setQueryData(schluessel.auftrag(auftrag.id), auftrag)
      void neuLaden()
    },
  })
}

/** Schon erstellte Rechnung, die selbst verschickt wurde – Thanato sendet nichts. */
export function useSelbstVerschickt() {
  const versandNeuLaden = useVersandNeuLaden()
  const auftragNeuLaden = useAuftragNeuLaden()
  return useMutation({
    mutationFn: async (v: { auftragId: string; am: string; weg: 'email' | 'post'; notiz: string }) => {
      const { data, error } = await api.POST('/api/auftraege/{aid}/selbst-verschickt', {
        params: { path: { aid: v.auftragId } },
        body: { am: v.am, weg: v.weg, notiz: v.notiz.trim() || null },
      })
      if (error) throw error
      return data
    },
    onSuccess: (_a, v) => Promise.all([auftragNeuLaden(v.auftragId), versandNeuLaden()]),
  })
}

export function useVersandAktion() {
  const neuLaden = useVersandNeuLaden()
  return useMutation({
    mutationFn: async (v: { versandId: string; aktion: 'abbrechen' | 'erneut' | 'als-versendet' }) => {
      const pfad = {
        abbrechen: '/api/versand/{vid}/abbrechen',
        erneut: '/api/versand/{vid}/erneut',
        'als-versendet': '/api/versand/{vid}/als-versendet',
      } as const
      const { data, error } = await api.POST(pfad[v.aktion], { params: { path: { vid: v.versandId } } })
      if (error) throw error
      return data
    },
    onSuccess: () => neuLaden(),
  })
}

/** Lädt das Sammel-PDF der ausgewählten Briefe und öffnet es zum Drucken. */
export function useBriefeDrucken() {
  const neuLaden = useVersandNeuLaden()
  return useMutation({
    mutationFn: async (versandIds: string[]) => {
      const { data, error } = await api.POST('/api/versand/druck', {
        body: { versand_ids: versandIds },
        parseAs: 'blob',
      })
      if (error) throw error
      const url = URL.createObjectURL(data as Blob)
      window.open(url, '_blank', 'noopener')
      setTimeout(() => URL.revokeObjectURL(url), 60_000)
    },
    onSuccess: () => neuLaden(), // beim ersten Druck sind Rechnungen entstanden
  })
}

// --- Mail-Einstellungen ------------------------------------------------------------------

export function useMailEinstellungen() {
  return useQuery({
    queryKey: ['mail-einstellungen'],
    queryFn: async () => {
      const { data, error } = await api.GET('/api/einstellungen/mail')
      if (error) throw error
      return data
    },
  })
}

export function useMailSpeichern() {
  const client = useQueryClient()
  return useMutation({
    mutationFn: async (eingabe: MailEingabe) => {
      const { data, error } = await api.PUT('/api/einstellungen/mail', { body: eingabe })
      if (error) throw error
      return data
    },
    onSuccess: (daten) => client.setQueryData(['mail-einstellungen'], daten),
  })
}

export function useTestmail() {
  return useMutation({
    mutationFn: async () => {
      const { data, error } = await api.POST('/api/einstellungen/mail/test')
      if (error) throw error
      return data.detail
    },
  })
}

// --- Buchhaltung (Actual) ------------------------------------------------------------------

export function useActualEinstellungen() {
  return useQuery({
    queryKey: ['actual-einstellungen'],
    queryFn: async () => {
      const { data, error } = await api.GET('/api/einstellungen/actual')
      if (error) throw error
      return data
    },
  })
}

export function useActualSpeichern() {
  const client = useQueryClient()
  return useMutation({
    mutationFn: async (eingabe: ActualEingabe) => {
      const { data, error } = await api.PUT('/api/einstellungen/actual', { body: eingabe })
      if (error) throw error
      return data
    },
    onSuccess: (daten) => client.setQueryData(['actual-einstellungen'], daten),
  })
}

export function useActualTesten() {
  return useMutation({
    mutationFn: async () => {
      const { data, error } = await api.POST('/api/einstellungen/actual/test')
      if (error) throw error
      return data.detail
    },
  })
}

export const buchungenSchluessel = ['zahlungen', 'fehlgeschlagen'] as const

export function useFehlgeschlageneBuchungen() {
  return useQuery({
    queryKey: buchungenSchluessel,
    queryFn: async () => {
      const { data, error } = await api.GET('/api/zahlungen', { params: { query: { buchung: 'fehlgeschlagen' } } })
      if (error) throw error
      return data
    },
    refetchInterval: 60_000,
  })
}

export function useErneutBuchen() {
  const client = useQueryClient()
  return useMutation({
    mutationFn: async () => {
      const { data, error } = await api.POST('/api/zahlungen/erneut-buchen', { body: {} })
      if (error) throw error
      return data.detail
    },
    onSuccess: () =>
      Promise.all([
        client.invalidateQueries({ queryKey: buchungenSchluessel }),
        client.invalidateQueries({ queryKey: schluessel.auftraege }),
      ]),
  })
}

// --- Kontoauszug ---------------------------------------------------------------------------

export function useKontoauszugPruefen() {
  return useMutation({
    mutationFn: async (inhalt: string) => {
      const { data, error } = await api.POST('/api/zahlungen/kontoauszug/pruefen', { body: { inhalt } })
      if (error) throw error
      return data
    },
  })
}

export function useKontoauszugUebernehmen() {
  const client = useQueryClient()
  return useMutation({
    mutationFn: async (zeilen: Uebernahme[]) => {
      const { data, error } = await api.POST('/api/zahlungen/kontoauszug/uebernehmen', { body: { zeilen } })
      if (error) throw error
      return data
    },
    onSuccess: () =>
      Promise.all([
        client.invalidateQueries({ queryKey: schluessel.auftraege }),
        client.invalidateQueries({ queryKey: offenePostenSchluessel }),
        client.invalidateQueries({ queryKey: ['zahlungen'] }),
        client.invalidateQueries({ queryKey: ['versand'] }),
      ]),
  })
}

// --- Anfragen an Institute -----------------------------------------------------------------

export const anfragenSchluessel = ['anfragen'] as const

export function useAnfragen() {
  return useQuery({
    queryKey: anfragenSchluessel,
    queryFn: async () => {
      const { data, error } = await api.GET('/api/anfragen')
      if (error) throw error
      return data
    },
  })
}

export function useAnfrageSenden() {
  const client = useQueryClient()
  return useMutation({
    mutationFn: async (v: { institutId: string; auftragIds: string[] }) => {
      const { data, error } = await api.POST('/api/anfragen', { body: { institut_id: v.institutId, auftrag_ids: v.auftragIds } })
      if (error) throw error
      return data.detail
    },
    onSuccess: () =>
      Promise.all([
        client.invalidateQueries({ queryKey: anfragenSchluessel }),
        client.invalidateQueries({ queryKey: schluessel.auftraege }),
      ]),
  })
}

/** Mehrere angefragte Fälle eines Instituts als bestätigt erfassen (eine Antwort-Mail). */
export function useBestaetigungen() {
  const client = useQueryClient()
  return useMutation({
    mutationFn: async (v: { institutId: string; auftragIds: string[]; notiz: string }) => {
      const { data, error } = await api.POST('/api/anfragen/bestaetigungen', {
        body: { institut_id: v.institutId, auftrag_ids: v.auftragIds, notiz: v.notiz.trim() || null },
      })
      if (error) throw error
      return data.detail
    },
    onSuccess: () =>
      Promise.all([
        client.invalidateQueries({ queryKey: anfragenSchluessel }),
        client.invalidateQueries({ queryKey: schluessel.auftraege }),
        client.invalidateQueries({ queryKey: ['startseite'] }),
      ]),
  })
}

/** Vorschau der Mail an eine Auskunftsstelle (welches Institut wurde beauftragt?). */
export function useErmittlungVorschau(auftragId: string, stelleId: string) {
  return useQuery({
    queryKey: ['ermittlung', auftragId, stelleId] as const,
    enabled: !!stelleId,
    queryFn: async () => {
      const { data, error } = await api.GET('/api/auftraege/{aid}/institut-erfragen', {
        params: { path: { aid: auftragId }, query: { stelle_id: stelleId } },
      })
      if (error) throw error
      return data
    },
  })
}

export function useInstitutErfragen() {
  const auftragNeuLaden = useAuftragNeuLaden()
  return useMutation({
    mutationFn: async (v: { auftragId: string; stelleId: string }) => {
      const { data, error } = await api.POST('/api/auftraege/{aid}/institut-erfragen', {
        params: { path: { aid: v.auftragId } },
        body: { stelle_id: v.stelleId },
      })
      if (error) throw error
      return data
    },
    onSuccess: (_d, v) => auftragNeuLaden(v.auftragId),
  })
}

export function useInstitutErmittelt() {
  const auftragNeuLaden = useAuftragNeuLaden()
  return useMutation({
    mutationFn: async (v: { auftragId: string; institutId: string | null; vermerk: string }) => {
      const { data, error } = await api.POST('/api/auftraege/{aid}/institut-ermittelt', {
        params: { path: { aid: v.auftragId } },
        body: { institut_id: v.institutId, vermerk: v.vermerk.trim() || null },
      })
      if (error) throw error
      return data
    },
    onSuccess: (_d, v) => auftragNeuLaden(v.auftragId),
  })
}

export function useBeauftragungAntwort() {
  const client = useQueryClient()
  return useMutation({
    mutationFn: async (v: { auftragId: string; bestaetigt: boolean; neuesInstitutId?: string; dortErfragen?: boolean; notiz?: string }) => {
      const { data, error } = await api.POST('/api/auftraege/{aid}/beauftragung', {
        params: { path: { aid: v.auftragId } },
        body: {
          bestaetigt: v.bestaetigt,
          neues_institut_id: v.neuesInstitutId || null,
          dort_erfragen: !!v.dortErfragen,
          notiz: v.notiz || null,
        },
      })
      if (error) throw error
      return data
    },
    onSuccess: () =>
      Promise.all([
        client.invalidateQueries({ queryKey: schluessel.auftraege }),
        client.invalidateQueries({ queryKey: anfragenSchluessel }),
      ]),
  })
}

// --- Anlagen -------------------------------------------------------------------------------

export function useAnlageHochladen() {
  const client = useQueryClient()
  return useMutation({
    mutationFn: async (v: { auftragId: string; datei: File; beschreibung?: string }) => {
      const params = new URLSearchParams({ dateiname: v.datei.name })
      if (v.beschreibung?.trim()) params.set('beschreibung', v.beschreibung.trim())
      // Rohdaten statt JSON (Dateien bis 20 MB); openapi-fetch kennt keinen Binär-Body
      const antwort = await fetch(`/api/auftraege/${v.auftragId}/anlagen?${params}`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/octet-stream', 'X-Requested-With': 'thanato' },
        body: v.datei,
      })
      if (!antwort.ok) {
        if (antwort.status === 413) throw new Error('Die Datei ist zu groß (höchstens 20 MB).')
        throw await antwort.json().catch(() => new Error('Hochladen fehlgeschlagen'))
      }
      return antwort.json()
    },
    onSuccess: (_r, v) => client.invalidateQueries({ queryKey: schluessel.auftrag(v.auftragId) }),
  })
}

export function useAnlageLoeschen() {
  const client = useQueryClient()
  return useMutation({
    mutationFn: async (v: { auftragId: string; anlageId: string }) => {
      const { data, error } = await api.DELETE('/api/anlagen/{anlage_id}', { params: { path: { anlage_id: v.anlageId } } })
      if (error) throw error
      return data
    },
    onSuccess: (_r, v) => client.invalidateQueries({ queryKey: schluessel.auftrag(v.auftragId) }),
  })
}
