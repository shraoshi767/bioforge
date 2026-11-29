import { motion } from 'framer-motion'
import { useEffect, useRef, useState } from 'react'

// A heading whose words blur into view one after another once it is on screen.
export default function BlurText({ text, id, className }: {
  text: string
  id?: string
  className?: string
}) {
  const ref = useRef<HTMLHeadingElement>(null)
  const [seen, setSeen] = useState(false)

  useEffect(() => {
    const observer = new IntersectionObserver(([entry]) => {
      if (!entry.isIntersecting) return
      setSeen(true)
      observer.disconnect()
    }, { threshold: 0.1 })
    observer.observe(ref.current!)
    return () => observer.disconnect()
  }, [])

  return (
    <h1 ref={ref} id={id} className={className} aria-label={text}>
      {text.split(' ').map((word, i) => (
        <motion.span key={i} aria-hidden="true" className="blur-word"
          initial={{ filter: 'blur(10px)', opacity: 0, y: 50 }}
          animate={seen ? {
            filter: ['blur(10px)', 'blur(5px)', 'blur(0px)'],
            opacity: [0, 0.5, 1],
            y: [50, -5, 0],
          } : undefined}
          transition={{ duration: 0.7, times: [0, 0.5, 1], ease: 'easeOut', delay: (i * 100) / 1000 }}>
          {word}
        </motion.span>
      ))}
    </h1>
  )
}
