import { useState } from 'react'

export default function ExplainableMetric({
  label,
  value,
  subtext,
  valueClass = 'text-slate-100',
  formula,
  inputs,
}) {
  const [open, setOpen] = useState(false)

  return (
    <div className="rounded-lg bg-slate-900 border border-slate-700/80 p-3 flex flex-col justify-between">
      <button
        type="button"
        onClick={() => setOpen((o) => !o)}
        aria-expanded={open}
        className="w-full text-left group"
      >
        <div className="flex items-center justify-between gap-2">
          <span className="text-xs text-slate-400 group-hover:text-slate-200">{label}</span>
          <span className="text-[11px] text-emerald-400/90 group-hover:text-emerald-300">
            {open ? 'Hide' : 'Formula'}
          </span>
        </div>
        <p className={`mt-1 text-lg font-semibold nt-num ${valueClass}`}>{value}</p>
        {subtext && <p className="mt-0.5 text-xs text-slate-400">{subtext}</p>}
      </button>

      {open && (
        <div className="mt-2.5 pt-2.5 border-t border-slate-700 text-xs space-y-1 text-slate-300">
          {formula && (
            <p>
              <span className="font-semibold text-emerald-400">Formula: </span>
              <span className="nt-num text-slate-200">{formula}</span>
            </p>
          )}
          {inputs && (
            <p className="text-slate-400">
              <span className="font-semibold text-slate-300">Inputs: </span>
              {inputs}
            </p>
          )}
        </div>
      )}
    </div>
  )
}
