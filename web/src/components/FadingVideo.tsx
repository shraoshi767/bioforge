import { useEffect, useRef } from 'react'

const FADE_MS = 500
const FADE_OUT_LEAD = 0.55 // seconds before the end

// A looping background video that fades through black. The fades are driven frame by frame
// (no CSS transitions) and the loop is done by hand on "ended".
export default function FadingVideo({ src, className }: { src: string; className: string }) {
  const ref = useRef<HTMLVideoElement>(null)

  useEffect(() => {
    const video = ref.current!
    // People who ask for less motion get a still first frame.
    const still = window.matchMedia('(prefers-reduced-motion: reduce)').matches
    let frame = 0
    let timer = 0
    let fadingOut = false
    video.muted = true
    if (still) video.autoplay = false

    // Each fade resumes from the current opacity and cancels the one before it.
    const fadeTo = (target: number, duration = FADE_MS) => {
      cancelAnimationFrame(frame)
      const from = Number(video.style.opacity) || 0
      const start = performance.now()
      const step = (now: number) => {
        const t = Math.min(Math.max((now - start) / duration, 0), 1)
        video.style.opacity = String(from + (target - from) * t)
        if (t < 1) frame = requestAnimationFrame(step)
      }
      frame = requestAnimationFrame(step)
    }
    const play = () => { video.play().catch(() => undefined) } // autoplay may be refused

    const onLoaded = () => {
      video.style.opacity = '0'
      if (still) video.pause()
      else play()
      fadeTo(1)
    }
    const onTimeUpdate = () => {
      const left = video.duration - video.currentTime
      if (!fadingOut && left <= FADE_OUT_LEAD && left > 0) {
        fadingOut = true
        fadeTo(0)
      }
    }
    const onEnded = () => {
      cancelAnimationFrame(frame)
      video.style.opacity = '0'
      timer = window.setTimeout(() => {
        video.currentTime = 0
        play()
        fadingOut = false
        fadeTo(1)
      }, 100)
    }

    video.addEventListener('loadeddata', onLoaded)
    video.addEventListener('timeupdate', onTimeUpdate)
    video.addEventListener('ended', onEnded)
    if (video.readyState >= 2) onLoaded() // loaded before the listener was attached
    return () => {
      cancelAnimationFrame(frame)
      window.clearTimeout(timer)
      video.removeEventListener('loadeddata', onLoaded)
      video.removeEventListener('timeupdate', onTimeUpdate)
      video.removeEventListener('ended', onEnded)
    }
  }, [src])

  return (
    <video ref={ref} className={className} src={src} autoPlay muted playsInline preload="auto"
      style={{ opacity: 0 }} aria-hidden="true" tabIndex={-1} />
  )
}
