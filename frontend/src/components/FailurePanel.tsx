import type { FailureProbability } from '../types'

interface Props {
  failure?: FailureProbability | null
}

// Decryption failure probability of the Kyber-style encryption built on these parameters.
// The lattice-estimator itself does not compute this.
export default function FailurePanel({ failure }: Props) {
  if (!failure) return null
  const delta = failure.log2_delta
  const ok = delta != null && delta <= -128
  return (
    <div>
      <h3 className="text-sm font-semibold text-slate-700 mb-2">Decryption Failure Probability</h3>
      <div className="rounded-lg border border-slate-200 overflow-hidden text-sm">
        <table className="w-full">
          <tbody>
            <tr>
              <td className="px-4 py-2 text-slate-600">One message bit wrong (p)</td>
              <td className="px-4 py-2 text-right font-mono">
                {failure.log2_p_coefficient != null ? `2^${failure.log2_p_coefficient}` : '< 2^-1000'}
              </td>
            </tr>
            <tr className={`border-t border-slate-100 ${ok ? 'bg-green-50' : 'bg-red-50'}`}>
              <td className="px-4 py-2 font-medium">
                Whole message wrong (δ, {failure.message_bits} bits)
              </td>
              <td className={`px-4 py-2 text-right font-mono font-semibold ${ok ? 'text-green-700' : 'text-red-600'}`}>
                {delta != null ? `2^${delta}` : '< 2^-1000'}
              </td>
            </tr>
          </tbody>
        </table>
      </div>
      <p className="text-xs text-slate-400 mt-1">
        Kyber-style encryption, one bit per coefficient, exact distribution of the
        noise{failure.compressed ? ' including ciphertext compression' : ', no ciphertext compression'}.
        For comparison, ML-KEM has δ ≤ 2^-138.8.
      </p>
    </div>
  )
}
