import { type ReactNode, useState } from 'react'
import { Link } from 'react-router'
import { newKey, passMessage } from '../../lib/passedMessages'

interface Props {
  text: string
  label?: string
  className: string
  children: ReactNode
}

/** Opens a message on the Explain page without putting its text in the address or the browser's history. */
export function ExplainLink({ text, label, className, children }: Props) {
  const [key] = useState(newKey)
  return (
    <Link to="/explain" state={{ message: key }} onClick={() => passMessage(key, text)} aria-label={label} className={className}>
      {children}
    </Link>
  )
}
