export default function HowToRead() {
  return (
    <div className="card">
      <h1>How to read this</h1>
      <h2>Risk is an estimate, not a diagnosis</h2>
      <p>
        Each result shows how closely your answers resemble people in a dataset who already live
        with that condition. It is a <strong>risk profile</strong>. It does not forecast what will
        happen to you, and only a doctor can tell whether a condition is present.
      </p>
      <h2>What the percentage means</h2>
      <p>
        The circle shows, out of 100, the share of people with answers like yours in that
        condition&apos;s data who had the condition. It is <strong>not your personal chance</strong>{' '}
        and not a forecast. Data with many cases, such as the kidney hospital sample, gives higher
        numbers than the general public would. Percentages for different conditions cannot be
        compared with each other.
      </p>
      <h2>What the bands mean</h2>
      <dl>
        <dt>Low</dt>
        <dd>Your answers look less like people with the condition. It does not rule it out.</dd>
        <dt>Medium</dt>
        <dd>A level chosen so that most people with the condition in the data fall here or higher.
          Many people in this band do not have it.</dd>
        <dt>High</dt>
        <dd>A larger share of people in the data with answers like these had the condition.</dd>
      </dl>
      <p>
        Stroke is rare, so its bands are relative: High means a group in which strokes were at
        least three times as common as average. Most people in that group had not had one.
      </p>
      <p>
        Bands compare you with the people in the data. For four conditions that data comes from
        surveys in the United States, and the kidney data comes from a single hospital in India.
      </p>
      <h2>Doctor-visit advice</h2>
      <p>
        The advice follows written rules applied to your bands and your measured values. The most urgent rule wins. A language model may write the wording, but it never
        decides the advice.
      </p>
      <h2>What this tool cannot do</h2>
      <ul>
        <li>It cannot diagnose, treat or rule out any condition.</li>
        <li>It has not been validated on the general Indian population.</li>
        <li>It covers only high blood pressure, diabetes, stroke, obesity and kidney disease.</li>
        <li>The medical rules it uses are marked unverified until a clinician checks them.</li>
        <li>It is not for emergencies or for children.</li>
      </ul>
      <p><strong>In an emergency call 112 or go to the nearest hospital.</strong></p>
    </div>
  )
}
