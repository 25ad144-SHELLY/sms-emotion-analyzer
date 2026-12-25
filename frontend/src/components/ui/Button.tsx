import type { ButtonHTMLAttributes } from 'react'

const STYLE = {
  primary: 'bg-accent text-white hover:brightness-115',
  secondary: 'border border-line text-soft hover:border-accent/60 hover:text-ink',
  danger: 'border border-danger/50 text-danger hover:bg-danger/10',
}

export function Button({ kind = 'secondary', className = '', ...props }: ButtonHTMLAttributes<HTMLButtonElement> & { kind?: keyof typeof STYLE }) {
  return (
    <button
      type="button" {...props}
      className={`inline-flex items-center justify-center gap-2 rounded-lg px-4 py-2.5 text-sm font-semibold transition disabled:cursor-not-allowed disabled:opacity-45 ${STYLE[kind]} ${className}`}
    />
  )
}
