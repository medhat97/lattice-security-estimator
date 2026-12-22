// Optional inputs used only for the decryption failure probability.
interface Values {
  eta2?: number
  du?: number
  dv?: number
}

interface Props {
  values: Values
  isCB: boolean
  onChange: (key: keyof Values, raw: string) => void
}

function Small({ label, value, onChange, hint }: {
  label: string; value?: number; onChange: (v: string) => void; hint: string
}) {
  return (
    <div>
      <label className="block text-xs font-medium text-slate-600 mb-1">{label}</label>
      <input
        type="number"
        value={value ?? ''}
        onChange={e => onChange(e.target.value)}
        className="w-full border border-slate-300 rounded-lg px-2 py-1.5 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-400"
      />
      <p className="text-[11px] text-slate-400 mt-0.5">{hint}</p>
    </div>
  )
}

export default function EncryptionFields({ values, isCB, onChange }: Props) {
  return (
    <div className="space-y-2">
      <p className="text-xs font-semibold text-slate-500 uppercase tracking-wide">
        Encryption (for the failure probability, optional)
      </p>
      <div className={`grid gap-3 ${isCB ? 'grid-cols-3' : 'grid-cols-2'}`}>
        {isCB && (
          <Small label="η₂ — ciphertext noise" value={values.eta2} onChange={v => onChange('eta2', v)}
            hint="Kyber: 2 (default η)" />
        )}
        <Small label="du — bits of u" value={values.du} onChange={v => onChange('du', v)}
          hint="Kyber: 10 or 11" />
        <Small label="dv — bits of v" value={values.dv} onChange={v => onChange('dv', v)}
          hint="Kyber: 4 or 5" />
      </div>
    </div>
  )
}
