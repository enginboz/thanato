import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api, type Stammdaten } from './client'

export const schluessel = {
  ich: ['ich'] as const,
  stammdaten: ['stammdaten'] as const,
}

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
    onSuccess: (gespeichert) => client.setQueryData(schluessel.stammdaten, gespeichert),
  })
}
