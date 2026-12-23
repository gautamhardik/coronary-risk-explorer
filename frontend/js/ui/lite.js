// Light mode for machines that cannot draw the effects smoothly (no graphics card, remote desktop, old laptop).
// It switches off looping decoration, blur and glass, and lets the 3D scenes idle. Data, layout and controls stay the same.
// `?effects=full` or `?effects=lite` in the address overrides the detection.
const root = document.documentElement;
const SOFTWARE = /swiftshader|llvmpipe|softpipe|basic render|software/i;
const SLOW_FRAME_MS = 60;

export const isLite = () => root.classList.contains('lite');

function enterLite() { root.classList.add('lite'); }

function softwareRendered() {
  try {
    const gl = document.createElement('canvas').getContext('webgl2');
    if (!gl) return true;
    const info = gl.getExtension('WEBGL_debug_renderer_info');
    const name = gl.getParameter(info ? info.UNMASKED_RENDERER_WEBGL : gl.RENDERER);
    gl.getExtension('WEBGL_lose_context')?.loseContext();   // do not hold one of the browser's few contexts
    return SOFTWARE.test(String(name));
  } catch { return true; }
}

/** After the page has settled, take the median of 40 frames (or of 4 seconds): slow frames switch the light mode on. */
function measureFrames() {
  const times = [];
  let last = 0, began = 0;
  const tick = now => {
    if (document.hidden) { last = 0; began = 0; times.length = 0; requestAnimationFrame(tick); return; }   // a background tab is not a slow one
    if (last) times.push(now - last); else began = now;
    last = now;
    if (times.length < 40 && now - began < 4000) { requestAnimationFrame(tick); return; }
    times.sort((a, b) => a - b);
    if (times[Math.floor(times.length / 2)] > SLOW_FRAME_MS) enterLite();
  };
  requestAnimationFrame(tick);
}

const wanted = new URLSearchParams(location.search).get('effects');
if (wanted === 'lite' || (wanted !== 'full' && softwareRendered())) enterLite();
else if (wanted !== 'full') setTimeout(measureFrames, 5000);
