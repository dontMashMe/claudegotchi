// Pipe the binary PPM frames into ImageMagick as described in README.md.
const { readFileSync } = require("node:fs");
const path = require('node:path');
const vm = require('node:vm');

const renderer = vm.createContext({});
for (const name of ['pet', 'display']) {
  vm.runInContext(readFileSync(path.join(__dirname, '../preview', name + '.js'), 'utf8'), renderer);
}
const frames = [];
for (let t = 0; t < 16; t++) {
  const pixels = Buffer.alloc(240 * 240 * 3);
  function box(x, y, w, h, color) {
    const left = Math.max(0, x), right = Math.min(240, x + w);
    if (left >= right) return;
    const rgb = Buffer.from(color.slice(1), 'hex');
    for (let row = Math.max(0, y); row < Math.min(y+h, 240); row++) {
      pixels.fill(rgb, 3 * (240*row + left), 3 * (240*row + right));
    }
  }
  renderer.drawPanel(box, {...renderer.getView('working', null), greeting: true}, t, '');
  frames.push(Buffer.from('P6\n240 240\n255\n'), pixels);
}
process.stdout.write(Buffer.concat(frames));
