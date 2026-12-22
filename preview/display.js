// Fixed 240 × 240 composition. All drawing uses integer rectangles, including type.
const glyphs = {
  A:'0e11111f111111', B:'1e11111e11111e', C:'0f10101010100f', D:'1e11111111111e',
  E:'1f10101e10101f', F:'1f10101e101010', G:'0f10101711110f', H:'1111111f111111',
  I:'0e04040404040e', J:'0702020212120c', K:'11121418141211', L:'1010101010101f',
  M:'111b1515111111', N:'11191513111111', O:'0e11111111110e', P:'1e11111e101010',
  Q:'0e11111115120d', R:'1e11111e141211', S:'0f10100e01011e', T:'1f040404040404',
  U:'1111111111110e', V:'11111111110a04', W:'11111115151b11', X:'11110a040a1111',
  Y:'11110a04040404', Z:'1f01020408101f',
  0:'0e11111111110e', 1:'040c040404040e', 2:'0e11010204081f', 3:'1e01010e01011e',
  4:'02060a121f0202', 5:'1f10101e01011e', 6:'0e10101e11110e', 7:'1f010204080808',
  8:'0e11110e11110e', 9:'0e11110f01010e', ':':'00040400040400', '%':'18190204081303',
  '!':'04040404040004', '?':'0e110102040004', '.':'00000000000606', '-':'0000001f000000'
};
const font = Object.fromEntries(Object.entries(glyphs).map(([k,v]) =>
  [k,v.match(/../g).map(s=>parseInt(s,16))]));
const titles = { idle:'Napping', working:'Working', waiting:'Needs input',
  done:'All done!', offline:'Offline', boot:'Starting', limit:'Limit reached' };

function getView(state, usage) {
  const values = (state === 'offline' || !usage) ? [null,null] : usage;
  const peak = Math.max(...values);
  const pose = peak >= 100 && state === 'idle' ? 'limit' : state;
  return {pose, values, hot:peak >= 80};
}

function drawPanel(box, view, t, clock) {
  const {pose, values, hot} = view;
  const white='#fff9ec', gold='#ffdc87', mint='#89f3d9', pink='#ff9fbc', navy='#201c40';
  function label(msg,x,y,s,c=white) {
    if (x===null) x=Math.round(120-(msg.length*3-0.5)*s);
    for(const ch of msg.toUpperCase()) {
      font[ch]?.forEach((bits,row)=>{
        for(let i=0;i<5;i++) if(bits & (16>>i)) box(x+i*s,y+row*s,s,s,c);
      });
      x+=6*s;
    }
  }
  function star(x,y,r,c) {
    box(x-r,y,2*r+2,2,c);
    box(x,y-r,2,2*r+2,c);
    if (r>3) box(x-1,y-1,4,4,c);
  }
  function disc(x,y,r,c) {
    for(let i=-r;i<=r;i+=2) {
      const w=Math.round(Math.sqrt(r*r-i*i)/2)*2;
      if(w) box(x-w,y+i,w*2,2,c);
    }
  }
  // Blue hour. The foreground is drawn in 2px steps like the sprite.
  box(0,0,240,240,navy);
  const sky=['#282455','#302a64','#383173','#453883','#534290','#674e9f',
             '#815cad','#9d70b8','#c683bc','#eda0bf','#ffb8bf'];
  sky.forEach((c,i)=>box(0,i*12,240,12,c));
  disc(181,48,22,'#615098');
  disc(181,48,18,gold);
  disc(181,46,16,'#fff2bc');
  for(let y=28; y<58; y+=2) {
    const w=Math.round(Math.sqrt(256-(y-42)**2)/2)*2;
    box(189-w,y,2*w,2,sky[Math.floor(y/12)]);
  }
  const stars=[[28,62],[54,40],[91,59],[125,22],[153,38],[210,75],[192,83],[13,86],[141,76]];
  stars.forEach(([x,y],i)=>star(x,y,[2,2,4,2,2,0][(i+Math.floor(t/3))%6],i%3?white:gold));
  for(let i=0;i<30;i++) {
    const x=i*73%238, y=4+i*43%96;
    if (y>34 || (x>100 && x<150)) box(x,y,2,2,'#c7c4f9');
  }
  // Bands of distant cloud.
  for(const [x,y,w] of [[0,78,56],[26,86,56],[142,94,58],[184,90,56],[54,72,16],[18,92,24]]) {
    box(x,y,w,4,'#db96ca');
    box(x+10,y-4,Math.max(w-20,0),4,'#db96ca');
    box(x+6,y-6,10,2,'#db96ca');
  }
  function fir(x,y,h,base,snow) {
    box(x-2,y-h,4,h,base);
    for(let layer=0;layer<3;layer++){
      const top=y-h+layer*Math.floor(h/4);
      const n=Math.floor(h/7)+layer;
      for(let j=0;j<n;j++){
        const w=2+2*Math.floor(j*0.85);
        box(x-w,top+j*2,w*2,2,base);
        if(j<n-2) box(x-w,top+j*2,w,2,snow);
      }
    }
  }
  box(0,124,240,40,'#77599a');
  for(let i=0;i<19;i++) fir(i*14,136,24+i*17%32,'#77599a','#b694cd');
  for(const [x,y,h] of [[12,148,72],[46,144,42],[68,146,32],[174,142,36],[201,144,54],[230,148,78]]) {
    fir(x,y,h,'#39386e','#8886c7');
  }
  box(0,144,240,32,'#aaa9e7');
  box(0,140,52,4,'#aaa9e7');
  box(208,138,32,6,'#aaa9e7');
  box(0,150,240,26,'#dbdafa');
  box(0,146,32,6,'#dbdafa');
  box(194,146,46,6,'#dbdafa');
  for(let i=0;i<15;i++) box(i*47%232,152+i*7%22,6,2,i%2?white:'#c0b9ee');
  for(let i=0;i<24;i++) {
    const y=(i*41+t*(1+i%2))%154;
    const x=(i*67+Math.floor(y/5))%240;
    if (y>30) box(x,y,2,2,white);
  }
  box(66,160,108,6,'#a09ad7');
  box(82,166,76,2,'#b3ace6');
  const f = ['working','done'].includes(pose)?t:Math.floor(t/2);
  paintPet((x,y,w,h,c)=>box(120+x*2,164+y*2,w*2,h*2,c),pose==='boot'?'done':pose,f,hot);
  if(pose==='idle') {
    for(let i=0;i<3;i++) label('Z',150+i*9,88-i*10-Math.floor(t/3)%6,1+Number(i===2));
  }
  if(pose==='working') {
    // A mug, with two wisps of steam.
    box(34,150,10,10,'#432649');
    box(36,152,6,6,'#dbdafa');
    box(40,148,18,16,'#432649');
    box(42,150,14,12,'#dc5678');
    box(42,150,14,4,'#ffb0ac');
    for(let i=0;i<2;i++) for(let j=0;j<4;j++)
      box(44+i*6+(j+Math.floor(t/2)+i)%2*2,144-j*3-(t+i*2)%3,2,3,white);
  }
  if(pose==='waiting') {
    const y=64+(f%3)*2;
    box(149,y,24,28,navy);
    box(151,y+2,20,24,white);
    box(151,y+26,6,4,white);
    label('!',156,y+7,2,navy);
  }
  if(pose==='done') {
    for(let i=0;i<18;i++) {
      const y=46+(t*5+17*i)%100;
      box((i%2?158:14)+i*17%66,y,4,6,[mint,pink,gold][i%3]);
    }
  }
  if (view.greeting || view.album) {
    // Standalone album loop. No clock, connection or subscription claims.
    label(view.album ? titles[pose] : 'Merry Christmas!',null,190,2);
    const y = t%8 < 4 ? 214 : 216;
    box(113,y,6,2,pink);
    box(121,y,6,2,pink);
    for(let i=0;i<5;i++) box(111+2*i,y+2+2*i,18-4*i,2,pink);
    for(const x of [88,150]) star(x,219,2,gold);
    return;
  }
  if (pose==='boot') {
    label('Claudegotchi',null,189,2);
    box(48,218,144,5,'#463f68');
    box(48,218,Math.min(t*8,144),5,mint);
    return;
  }
  label(clock,12,13,3,'#151636');
  label(clock,12,11,3);
  if(pose==='offline') {
    label('X',214,13,2,pink);
  } else {
    for(let i=0;i<4;i++) box(206+i*6,24-i*4,4,4+i*4,white);
  }
  const status= titles[pose];
  const color={done:mint,waiting:gold,offline:pink,limit:pink}[pose]||white;
  label(status,null,188,2,color);
  if(values.every(v=>v==null)) {
    label(pose==='offline'?'Reconnecting':'Usage unavailable',null,215,2,'#c6c2ea');
    return;
  }
  values.forEach((v,i)=>{
    const x=8+i*116;
    const color=v>=100?pink:v>=80?gold:i?'#c2a3ff':mint;
    label(i?'7D':'5H',x,215,2,'#dcd7ff');
    box(x+28,219,26,6,'#504870');
    if(v==null) {label('--',x+60,215,2); return;}
    box(x+28,219,Math.round(v*0.26),6,color);
    // Keep the tiny panel at whole percentages without showing 100% early.
    label(Math.floor(v)+'%',x+60,215,2,color);
  });
}
