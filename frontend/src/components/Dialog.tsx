import { useEffect, useRef, type ReactNode } from 'react'
import { createPortal } from 'react-dom'

/** Modaler Dialog auf Basis von <dialog> (Fokusfalle, Esc und Hintergrund bringt der Browser mit).
 *  Per Portal an <body> gehängt: So entsteht kein verschachteltes <form>, wenn der Dialog aus
 *  einem Formular heraus geöffnet wird. */
export function Dialog({
  offen,
  titel,
  onSchliessen,
  children,
}: {
  offen: boolean
  titel: string
  onSchliessen: () => void
  children: ReactNode
}) {
  const ref = useRef<HTMLDialogElement>(null)

  useEffect(() => {
    const d = ref.current
    if (!d) return
    if (offen && !d.open) d.showModal()
    if (!offen && d.open) d.close()
  }, [offen])

  return createPortal(
    <dialog
      ref={ref}
      aria-label={titel}
      onClose={onSchliessen}
      className="m-auto w-full max-w-3xl rounded-xl bg-transparent p-0 backdrop:bg-slate-900/40"
    >
      {offen && children}
    </dialog>,
    document.body,
  )
}
