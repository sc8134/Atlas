import { useEffect, useState } from 'react'

interface TypewriterResult {
  displayed: string
  isDone: boolean
}

export function useTypewriter(text: string): TypewriterResult {
  const speed = text.length < 20 ? 25 : 15
  const [displayed, setDisplayed] = useState('')
  const [isDone, setIsDone] = useState(false)

  useEffect(() => {
    setDisplayed('')
    setIsDone(false)
    if (!text) {
      setIsDone(true)
      return
    }
    let index = 0
    let timeoutId: ReturnType<typeof setTimeout>

    function step() {
      index += 1
      setDisplayed(text.slice(0, index))
      if (index < text.length) {
        timeoutId = setTimeout(step, speed)
      } else {
        setIsDone(true)
      }
    }

    timeoutId = setTimeout(step, speed)
    return () => clearTimeout(timeoutId)
  }, [text, speed])

  return { displayed, isDone }
}
