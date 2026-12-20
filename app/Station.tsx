// A small relief print. Keep the cuts deterministic across renders.
function pine(seed: number) {
  let path = "M0 0";
  for (let side = 0; side < 2; side++) {
    for (let i = 1; i < 20; i++) {
      const y = side ? 20 - i : i;
      const x = (side ? 1 : -1) * (2 + y * (y % 2 ? .92 : .53) + Math.sin(i * seed) * 2);
      path += `L${x.toFixed(1)} ${y * 4.6}`;
    }
    path += side ? "Z" : "L1 81 1 100 -1 100 -1 81";
  }
  return path;
}

export default function Station() {
  return (
    <svg className="station" viewBox="0 0 550 415" role="img" aria-label="A radio tower and a little cabin among the pines above a winding valley at sunset">
      <defs>
        <clipPath id="hills"><path d="M15 248 Q23 167 122 114 C173 89 300 36 400 81 Q529 137 535 251 Q531 316 456 352 C342 407 162 399 63 332 Q11 299 15 248Z"/></clipPath>
        <pattern id="cuts" width="5" height="8" patternUnits="userSpaceOnUse" patternTransform="rotate(34)">
          <path d="M1 0V8" stroke="#faf3db" strokeWidth="1.25"/>
        </pattern>
        <pattern id="ripples" width="49" height="11" patternUnits="userSpaceOnUse">
          <path d="M0 1h28m7 0h10M12 6h29" stroke="#507266" strokeWidth=".85"/>
        </pattern>
        {[1,2,3].map(n => <path key={n} id={`fir${n}`} d={pine(n)}/>)}
        <path id="ridge" d="M0 235L72 180 91 187 132 160 151 165 166 158 244 208 291 196 351 146 367 152 406 133 434 155 446 152 550 201V400H0Z"/>
        <filter id="rough" x="-10%" y="-10%" width="120%" height="120%">
          <feTurbulence baseFrequency=".37" numOctaves="3" result="grain"/>
          <feDisplacementMap in="SourceGraphic" in2="grain" scale="2.7" xChannelSelector="R" yChannelSelector="G"/>
        </filter>
      </defs>
      <g filter="url(#rough)">
        <g clipPath="url(#hills)">
          <path fill="#f0e3c6" d="M0 0H550V415H0Z"/>
          <circle cx="366" cy="152" r="70" fill="#e67d4d"/>
          <path d="M15 149h91l45-4 37 4h54m103-27h42l15-3 50 3h85M37 173h162m96-14h142" fill="none" stroke="#fff5dc" strokeWidth="3"/>
          <use href="#ridge" fill="#a3b29a"/>
          <use href="#ridge" fill="url(#cuts)"/>
          <path d="M0 173Q68 216 151 208T321 228Q369 219 420 186T564 194V386H0Z" fill="#719485"/>
          <path d="M0 232Q66 222 119 231T253 247Q357 231 433 209L545 233V394H0Z" fill="#446f60"/>
          <path d="M0 284Q95 228 235 256T555 233V399H0Z" fill="#f6e7c5"/>
          <path d="M0 284Q95 228 235 256T555 233V399H0Z" fill="url(#ripples)"/>
          <path fill="#294f42" d="M0 188Q134 195 198 248L334 274 210 281 300 302 0 354Z"/>
          <path fill="#7f925a" d="M36 282Q133 227 243 243T397 302L487 405H12Z"/>
          <path fill="#f6d59a" d="M177 266C253 287 345 292 271 329Q205 361 253 388H142Q118 361 216 330T177 266Z"/>
          <path fill="#214639" d="M-5 269Q87 251 148 292L221 308Q156 318 116 385H0ZM255 379C319 302 386 313 407 273Q439 240 560 214V408H232Z"/>
          {Array.from({length: 54}, (_,i) => {
            const x = i < 21 ? i * 5 : 353 + (i - 21) * 6;
            const y = x < 150 ? 282 + x * .22 : 324 - (x - 350) * .42;
            const scale = .22 + Math.abs(275 - x) / 365 * (1 + Math.sin(i * 21) * .53);
            return <use key={i} href={`#fir${1+i%3}`} transform={`translate(${x} ${y - scale * 100}) scale(${scale})`} fill={i%4 ? "#214639" : "#375f4b"}/>;
          })}
          <g fill="none" stroke="#f7e5ae" strokeLinecap="round">
            {Array.from({length: 50}, (_,i) => <path key={i} d={`M${72+(i*67)%332} ${288+(i*47)%90}l${i%5+2} -${i%9+2}`}/>)}
            <path d="M42 306q54-26 108 2M100 324l54-8m136 39q43-36 106-38m-75 32l44-16m-26 30l67-27"/>
          </g>
          <g stroke="#203f33" strokeWidth="2.8" strokeLinejoin="round">
            <path fill="#f4d4a1" d="M107 241v29h81v-29l-22-20h-40Z"/>
            <path fill="#ba5333" d="M101 244l23-26h48l21 26h-51l-18-22Z"/>
            <path fill="#294f42" d="M116 253h9v17h-9zm26-9h46v26h-46z"/>
            <path stroke="#f4cf8f" strokeWidth="7" d="M154 253v8m15-8v8"/>
            <path d="M109 272h86m-92 4h60"/>
          </g>
        </g>
        <g stroke="#1c4234" fill="none" strokeLinecap="round" strokeLinejoin="round">
          <path strokeWidth="1.2" d="M234 87Q195 174 86 239M234 87Q268 170 399 265M233 145Q204 225 158 239"/>
          <path strokeWidth="3" d="M223 258L233 70h3l9 188m-27 0h32M234 71V19"/>
          <path strokeWidth="1.7" d="M232 94l5 12-6 11 8 13-9 13 10 14-12 15 13 15-14 16 16 16-18 18 20 20m-22 0 20-20-18-18 17-16-14-16 12-15-11-15 10-14-9-13 8-13-6-11 5-12"/>
          <path strokeWidth="3.5" d="M151 75l165-38M181 46l108-24"/>
          <path strokeWidth="2.2" d="M132 61l38 28m-6-35 38 28m-4-36 38 28m-3-36 38 28m-5-35 38 28m-6-35 38 28M169 35l25 21m11-29 25 21m11-29 25 21m11-30 25 21"/>
          <path strokeWidth="2.5" d="M57 107q10-1 16 6 2-9 14-14m0-17q8 0 12 5 3-7 11-9m316 8q8-3 15 2 1-7 10-10"/>
        </g>
      </g>
    </svg>
  );
}
