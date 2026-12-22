// Original sprite art. Coordinates are in sprite pixels with the floor at y = 0.
// Keep the colour count small and the loop within eight frames for export.
function paintPet(box, pose, frame, hot) {
  const ink = '#32223e', shade = '#dba292', fur = '#fff1cb', patch = '#f79454',
    rust = '#cd644d', blush = '#ff99a2', red = '#e34966', pink = '#ff8391',
    white = '#fffdf1', purple = '#8576bf', lilac = '#c9bef0', blue = '#62d8ef';
  const f = frame % 8;
  const sleeping = pose === 'idle', typing = pose === 'working', waving = pose === 'waiting';
  const jumping = pose === 'done', flat = pose === 'limit', sad = pose === 'offline';
  const bounce = jumping ? [0,-2,-5,-7,-7,-5,-2,0][f] : 0;
  const bob = typing ? f%2 : (f<4 ? 1 : 0);
  const x = typing ? -4 : 0;
  function rect(a,b,w,h,c=ink) { box(a+x,b+bounce,w,h,c); }
  function round(a,b,w,h,c,r=1) {
    rect(a+r,b,w-2*r,h,c);
    rect(a,b+r,w,h-2*r,c);
    if (r>1) rect(a+1,b+1,w-2,h-2,c);
  }
  function limb(a,b,w,h,c) {
    round(a,b,w,h,ink,2);
    round(a+1,b+1,w-2,h-2,c);
  }
  // Curled tail with a cream tip.
  const tail = [0,1,2,2,1,0,-1,-1][f];
  limb(-22,-7,15,7,patch);
  limb(-24,-12+tail,8,11-tail,patch);
  rect(-21,-6,5,4,patch);
  rect(-22,-7+tail,5,2,rust);
  round(-23,-11+tail,6,4,fur);
  rect(-15,-6,2,5,rust);
  limb(-12,flat?-9:-16,24,16-(flat?7:0),shade);
  round(-7,-8,15,7,fur,2);
  if (!flat) {
    // Scarf, including its loose end.
    limb(-17,-12+bob,10,6,red);
    rect(-15,-11+bob,2,4,fur);
    limb(-12,-14+bob,24,7,red);
    rect(-9,-12+bob,18,2,pink);
    rect(-6,-11+bob,2,3,fur);
    rect(5,-11+bob,2,3,fur);
  }
  const headY = (flat ? -21 : sleeping ? -26 : -31) + bob + (sad ? 2 : 0);
  const head = (a,b,w,h,c=ink) => rect(a,headY+b,w,h,c);
  // Stepped ear silhouettes. Mirror at the centre line.
  for (const right of [false,true]) {
    const ear = (a,b,w,h,c) => head(right ? -a-w : a,b,w,h,c);
    const coat = right ? fur : patch;
    ear(-14,-4,4,1);
    ear(-15,-3,6,2);
    ear(-15,-1,8,2);
    ear(-15,1,10,6);
    ear(-14,-3,4,9,coat);
    ear(-10,-1,2,6,coat);
    ear(-8,1,2,3,coat);
    ear(-13,-1,2,6,blush);
    ear(-11,1,2,4,blush);
  }
  head(-7,0,14,1);
  head(-10,1,20,6,fur);
  head(-15,6,30,11);
  head(-16,8,32,7);
  head(-13,17,26,2);
  head(-10,19,20,1);
  head(-14,4,28,12,fur);
  head(-15,8,30,6,fur);
  head(-12,15,24,3,shade);
  head(-10,17,20,2,shade);
  head(-12,14,24,3,fur);
  head(-9,17,18,1,fur);
  head(-14,4,10,4,patch);
  head(-10,2,5,4,patch);
  head(-14,7,7,2,patch);
  head(-7,4,4,2,patch);
  head(4,1,4,4,patch);
  head(5,5,2,1,patch);
  head(11,7,3,3,patch);
  head(13,9,2,3,patch);
  head(-12,12,4,2,blush);
  head(8,12,4,2,blush);
  const look = typing ? 1 : 0;
  for (const eye of [-7+look,5+look]) {
    if (flat) {
      for (let i=0;i<4;i++) {
        head(eye-1+i,9+i,1,1);
        head(eye+2-i,9+i,1,1);
      }
    } else if (sleeping || (!jumping && f===6 && !sad)) {
      head(eye-1,11,4,1);
      head(eye-2,10,1,1);
      head(eye+3,10,1,1);
    } else if (jumping) {
      head(eye-2,10,2,2);
      head(eye,8,2,2);
      head(eye+2,10,2,2);
    } else {
      head(eye,8,3,4);
      head(eye,8,1,1,white);
      if (sad) head(eye,12,2,3,blue);
    }
  }
  if (jumping || waving) {
    head(-2,12,4,3);
    head(-1,15,2,1);
    head(-1,14,2,1,pink);
  } else if (sad || flat) {
    head(-2,13,4,1);
    head(-3,14,1,1);
    head(2,14,1,1);
  } else {
    head(-3+look,12,1,1);
    head(-2+look,13,2,1);
    head(look,12,1,1);
    head(1+look,13,2,1);
    head(3+look,12,1,1);
  }
  if (!flat) {
    limb(-11,-5,9,5,fur);
    limb(2,-5,9,5,fur);
  }
  if (jumping || waving) {
    limb(12,-18+(jumping ? bob : tail*2),7,12-(jumping ? bob : tail*2),fur);
    rect(14,-16+(jumping ? bob : tail*2),3,3,blush);
    if (jumping) {
      limb(-19,-18+bob,7,12-bob,fur);
      rect(-17,-16+bob,3,3,blush);
    }
  }
  if (typing) {
    // Alternating paws on a keyboard, then the back of the display.
    limb(-10,-9+(f%2)*2,8,6,fur);
    limb(1,-7-(f%2)*2,8,6,fur);
    rect(-10,-4,31,4);
    rect(-9,-3,28,2,lilac);
    for(let i=0;i<4;i++){
      rect(i,-4-i*3,23,4);
      rect(i+1,-4-i*3,21,3,purple);
    }
    rect(4,-14,21,1,lilac);
    rect(4,-13,1,3,lilac);
    rect(10,-10,2,1,white);
    rect(13,-10,2,1,white);
    rect(10,-9,5,1,white);
    rect(11,-8,3,1,white);
    rect(12,-7,1,1,white);
  }
  if (hot && !flat && !sad) {
    const drop = Math.floor(f/2);
    head(-15,5+drop,2,2,blue);
    head(-16,7+drop,4,3,blue);
    head(-15,8+drop,1,1,white);
  }
}
