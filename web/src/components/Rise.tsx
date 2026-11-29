import { motion } from 'framer-motion'
import type { ReactNode } from 'react'

// Entrance animation: rise and sharpen. The filter is removed afterwards because a filtered
// parent stops the glass inside it from blurring what is behind.
export default function Rise({ delay = 0, className, whenSeen = false, children }: {
  delay?: number
  className?: string
  whenSeen?: boolean
  children: ReactNode
}) {
  const shown = { filter: 'blur(0px)', opacity: 1, y: 0, transitionEnd: { filter: 'none' } }
  return (
    <motion.div className={className} initial={{ filter: 'blur(10px)', opacity: 0, y: 20 }}
      {...(whenSeen
        ? { whileInView: shown, viewport: { once: true, amount: 0.15 } }
        : { animate: shown })}
      transition={{ delay, duration: 0.7, ease: 'easeOut' }}>
      {children}
    </motion.div>
  )
}
