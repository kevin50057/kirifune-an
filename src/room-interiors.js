import * as THREE from '../vendor/three.module.min.js';

// Rooms share the sill as their origin. The canal-side landing meets the
// doorway on the right; furniture footprints are also used for navigation.
const finishes=new Map();
function atlas(file,redraw) {
  if(finishes.has(file))return finishes.get(file);
  const value={tex:{value:null},ready:{value:0}};
  finishes.set(file,value);
  const image=new Image();
  image.onload=()=>{const tex=new THREE.Texture(image);tex.needsUpdate=true;
    value.tex.value=tex;value.ready.value=1;redraw();};
  image.src=new URL('../assets/rooms/'+file+'.webp',import.meta.url).href;
  return value;
}
export function buildInterior(name,redraw) {
  const scene=new THREE.Scene(), positions=[], normals=[], colors=[], kinds=[], solids=[];
  const wood=[.31,.205,.132], cedar=[.52,.37,.23], paper=[.79,.73,.60], charcoal=[.16,.17,.16];
  const axes=[[0,1,2],[2,1,0],[0,2,1]];
  function box(x,y,z,w,h,d,color,kind=0,solid=false) {
    if(solid) solids.push([x-w/2,x+w/2,z-d/2,z+d/2]);
    const soft=kind===2 && h>.12 && h<.31 && w>.3;
    const bevel=soft?Math.min(h*.44,.075):0;
    for(const [a,b,n] of axes) for(const side of [-1,1]) {
      const dim=[w,h,d],center=[x,y,z];
      const grid=axis=>soft?[0,bevel/dim[axis]*.34,bevel/dim[axis],1-bevel/dim[axis],1-bevel/dim[axis]*.34,1]:[0,1];
      const us=grid(a), vs=grid(b);
      for(let col=1;col<us.length;col++)for(let row=1;row<vs.length;row++)
      for(const [i,j] of [[0,0],[1,0],[1,1],[0,0],[1,1],[0,1]]) {
        const q=[0,0,0];q[a]=(us[col-1+i]-.5)*dim[a];q[b]=(vs[row-1+j]-.5)*dim[b];q[n]=side*dim[n]/2;
        let normal=[0,0,0];normal[n]=side;
        if(soft){
          const core=q.map((v,k)=>Math.min(dim[k]/2-bevel,Math.max(-dim[k]/2+bevel,v)));
          const delta=q.map((v,k)=>v-core[k]);const len=Math.hypot(...delta)||1;
          normal=delta.map(v=>v/len);
          for(let k=0;k<3;k++)q[k]=core[k]+bevel*normal[k];
        }
        positions.push(...q.map((v,k)=>center[k]+v));normals.push(...normal);colors.push(...color);kinds.push(kind);
      }
    }
  }
  function vessel(x,y,z,profile,color){
    const sides=24;
    for(let k=0;k<profile.length-1;k++) for(let i=0;i<sides;i++){
      for(const [j,l] of [[0,0],[1,0],[1,1],[0,0],[1,1],[0,1]]){
        const angle=(i+j)*Math.PI*2/sides,[r,h]=profile[k+l];
        const dh=profile[k+1][1]-profile[k][1],dr=profile[k+1][0]-profile[k][0],len=Math.hypot(dr,dh)||1;
        positions.push(x+r*Math.cos(angle),y+h,z+r*Math.sin(angle));
        normals.push(Math.cos(angle)*dh/len,-dr/len,Math.sin(angle)*dh/len);
        colors.push(...color);kinds.push(6);
      }
    }
  }
  const floor=-1.38;
  // The open doorway is 1.45 m wide. Panels and ceiling beams meet its lintel.
  box(0,floor-.09,2.65,5.9,.18,5.5,wood,1);
  for(let j=0;j<5;j++) for(let i=0;i<3;i++){
    box(-1.93+i*1.93,floor+.012,.52+j*1.06,1.90,.024,1.035,[.59,.55,.40],2);
  }
  box(-2.93,.12,2.65,.14,3,5.5,paper);
  box(0,.12,5.40,5.95,3,.14,paper);
  for(const [z,depth] of [[1.09,2.18],[4.5,1.8]])box(2.93,.12,z,.14,3,depth,paper);
  box(2.93,1.21,2.89,.15,.84,1.44,wood,1);
  box(0,1.69,2.6,6.25,.16,6.1,[.34,.27,.20],1);
  for(let z=.3;z<5.4;z+=1.18)box(0,1.53,z,6,.17,.12,wood,1);
  for(const x of [-2.83,2.83]) for(const z of [.04,2.14,3.63,5.3])box(x,.12,z,.12,3,.12,wood,1);
  for(const z of [.16,5.23])box(0,1.18,z,5.8,.08,.08,cedar,1);
  // Reed screen at the rear and low illuminated paper lamp.
  box(.3,.1,5.27,2.4,2.1,.09,[.69,.60,.46],3);
  for(let i=0;i<9;i++)box(-.9+i*.3,.1,5.19,.035,2.14,.045,wood,1);
  for(let i=0;i<4;i++)box(.3,-.95+i*.7,5.19,2.44,.032,.045,wood,1);
  function lantern(x,z) {
    box(x,floor+.38,z,.36,.70,.36,[.92,.66,.34],4,true);
    for(const dx of [-.18,.18]) for(const dz of [-.18,.18])box(x+dx,floor+.38,z+dz,.026,.74,.026,wood,1);
    for(const h of [.03,.72])box(x,floor+h,z,.43,.055,.43,charcoal);
  }
  lantern(2.13,1.05);
  if(name==='asamoya') {
    box(-1.48,floor+.27,2.4,1.62,.56,2.42,cedar,1,true);
    box(-1.48,floor+.56,2.4,1.40,.035,2.19,[.25,.38,.35],5);
    for(const x of [-2.24,-.72])box(x,floor+.61,2.4,.13,.14,2.52,cedar,1);
    for(const z of [1.22,3.58])box(-1.48,floor+.61,z,1.51,.14,.14,cedar,1);
  } else {
    const quilt=name==='ishine'?[.30,.37,.33]:name==='hokage'?[.40,.28,.25]:[.29,.34,.40];
    const width=name==='hokage'?.82:1.45;
    for(const x of (name==='hokage'?[-2.19,-1.1]:[-1.68])) {
      box(x,floor+.095,2.8,width,.19,2.18,[.83,.78,.66],2,true);
      box(x,floor+.20,2.55,width+.045,.15,1.63,quilt,2);
      box(x,floor+.245,3.57,width*.72,.16,.35,paper,2);
    }
    box(-1.65,floor+.36,.72,1.22,.10,.64,wood,1,true);
    for(const x of [-2.12,-1.18])box(x,floor+.18,.72,.1,.34,.46,wood,1);
    box(-1.8,floor+.46,.7,.38,.055,.24,charcoal);
    for(const x of [-1.89,-1.71])vessel(x,floor+.49,.7,[[.025,0],[.040,.02],[.052,.075],[.045,.080],[.039,.060],[0,.055]],paper);
    vessel(-1.33,floor+.42,.73,[[.05,0],[.083,.06],[.062,.13],[.045,.14],[.035,.13]],quilt);
    if(name==='ishine')for(let i=0;i<3;i++)box(-2.51,floor+.09+i*.05,.50+i*.38,.46,.18+i*.1,.31,[.37,.40,.38],3,true);
  }
  // The alcove and furniture cast soft contact shadows onto the tatami.
  if(name==='funami'){
    box(-.65,floor+.06,.74,.53,.12,.49,[.26,.31,.36],2,true);
    box(-2.67,floor+.19,3.00,.34,.36,1.58,wood,1,true);
    vessel(-2.64,floor+.38,3.62,[[.055,0],[.085,.12],[.059,.19],[.032,.22],[.03,.26],[.025,.24]],cedar);
  } else if(name==='hokage'){
    box(-2.60,floor+.16,2.93,.45,.31,1.55,wood,1,true);
    vessel(-2.53,floor+.32,3.50,[[.07,0],[.11,.06],[.093,.16],[.048,.20],[.040,.22]],charcoal);
    vessel(-2.52,floor+.53,3.50,[[.053,0],[.059,.13],[.043,.17],[.052,.18]],[.89,.65,.38]);
  } else if(name==='ishine'){
    box(-2.64,floor+.12,3.04,.41,.24,1.62,[.32,.31,.28],7,true);
    vessel(-2.59,floor+.24,3.40,[[.12,0],[.16,.05],[.16,.12],[.11,.13],[0,.08]],[.30,.35,.31]);
  } else {
    for(let j=0;j<6;j++)box(-.43,floor+.061,1.45+j*.40,.37,.059,.37,[.50,.38,.26],1);
    for(const x of [-1.78,-1.57])box(x,floor+.425,4.29,.17,.09,.26,paper,2);
  }
  // Support the hillside inn all the way down to the canal. At boat-eye
  // height the foundation and pier piles occlude the opposite bank.
  for(let row=0;row<7;row++){
    for(let col=0;col<7;col++){
      const start=Math.max(-.16,-.16+col*.91-(row%2)*.38);
      const end=Math.min(5.48,-.16+(col+1)*.91-(row%2)*.38);
      if(end>start)box(2.985,-1.56-row*.4,(start+end)/2,.24,.395,end-start-.008,[.285+.014*((col+row)%3),.285,.262],7);
    }
  }
  // Landing, treads and boat gunwale are real solids on the approach.
  const upstairs=name==='hokage'||name==='ishine';
  const count=upstairs?17:12, drop=upstairs?.15:.09;
  const level=i=>floor-Math.max(0,i-(upstairs?1:5))*drop;
  for(let i=0;i<count;i++){
    const h=level(i);
    box(3.02+i*.22,h-.07,2.9,.224,.17,1.75,upstairs?[.40,.39,.37]:cedar,upstairs?7:1);
    if(upstairs)box(3.11+i*.22,h+.013,2.90,.037,.024,1.72,[.52,.48,.41],7);
    for(const z of [1.96,3.86]){
      if(i%4===0){box(3.02+i*.22,h+.29,z,.095,.92,.095,wood,1);
        box(3.02+i*.22,h-1.55,z,.14,3.12,.14,wood,1);}
      box(3.02+i*.22,h+.72,z,.231,.073,.074,cedar,1);
    }
  }
  const berth=3.02+(count-1)*.22+1.04,deck=level(count-1)-.21;
  box(berth,deck,2.9,2.45,.24,4.3,wood,1);
  box(berth+1.15,deck+.24,2.9,.12,.42,4.4,cedar,1);
  // Horizontal weatherboards beneath the eave and slatted transom above the doorway.
  for(let i=0;i<9;i++)for(const z of [.99,4.57])box(3.04,-1.16+i*.255,z,.075,.22,1.68,wood,1);
  for(let j=0;j<12;j++)box(3.045,1.16,2.23+j*.12,.095,.63,.039,cedar,1);
  box(3.13,1.58,2.9,.7,.11,2.18,wood,1);
  if(name==='hokage'||name==='asamoya'){
    const shade=name==='hokage'?[.96,.59,.26]:[.86,.80,.62];
    const z=name==='hokage'?1.91:3.94;
    box(3.31,1.12,z,.032,.78,.032,charcoal);
    vessel(3.31,.32,z,[[.07,0],[.16,.08],[.205,.23],[.19,.39],[.10,.47],[.06,.48]],shade);
    for(const y of [.33,.78])box(3.31,y,z,.22,.036,.22,wood,1);
  }
  // A silk-mounted scroll hangs off the plaster. Its lower roller casts a thin shadow.
  box(-2.82,.19,2.89,.043,1.59,1.18,[.34,.30,.235],2);
  box(-2.77,-.63,2.89,.079,.074,1.31,wood,1);
  const art=atlas('room-scrolls',redraw),finish=atlas('room-finishes',redraw),stone=atlas('landing-stone',redraw);
  const number=['funami','hokage','ishine','asamoya'].indexOf(name);
  const painting=new THREE.Mesh(new THREE.PlaneGeometry(1.02,1.02),new THREE.ShaderMaterial({
    uniforms:{sheet:art.tex,hasSheet:art.ready,origin:{value:new THREE.Vector2(number%2*.5,number<2?.5:0)}},
    vertexShader:`varying vec2 st;void main(){st=uv;gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);}`,
    fragmentShader:`uniform sampler2D sheet;uniform float hasSheet;uniform vec2 origin;varying vec2 st;
      void main(){gl_FragColor=vec4(mix(vec3(.62,.55,.44),texture2D(sheet,origin+.005+st*.49).rgb*.86,hasSheet),1.);}`
  }));
  painting.rotation.y=Math.PI/2;painting.position.set(-2.786,.20,2.89);scene.add(painting);
  if(name==='ishine')vessel(-2.12,floor+.27,.84,[[.16,0],[.25,.09],[.26,.18],[.22,.20],[.17,.1],[0,.08]],[.32,.36,.34]);
  if(name==='asamoya'){
    box(-1.55,floor+.33,4.29,.72,.11,.40,cedar,1,true);
    for(const x of [-1.79,-1.31])box(x,floor+.16,4.29,.09,.31,.36,cedar,1);
    vessel(-2.16,floor,4.42,[[.17,0],[.22,.36],[.20,.37],[.16,.07],[0,.07]],cedar);
  }
  const g=new THREE.BufferGeometry();
  for(const [key,data,n] of [['position',positions,3],['normal',normals,3],['tint',colors,3],['kind',kinds,1]])g.setAttribute(key,new THREE.Float32BufferAttribute(data,n));
  const mat=new THREE.ShaderMaterial({uniforms:{surface:finish.tex,hasSurface:finish.ready,stoneMap:stone.tex,hasStone:stone.ready},side:THREE.DoubleSide,vertexShader:`attribute vec3 tint;attribute float kind;varying vec3 p,c,n;varying float k;void main(){p=position;c=tint;n=normal;k=kind;gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);}`,fragmentShader:`
   uniform sampler2D surface,stoneMap;uniform float hasSurface,hasStone;varying vec3 p,c,n;varying float k;
   void main(){float weave=.5+.5*sin(115.*p.x+87.*p.y+4.*sin(p.z*17.))*sin(121.*p.z+55.*p.y);
   float grain=sin(p.z*33.+p.y*19.+2.2*sin(1.2*p.x+2.*p.z));
   float light=.72+.16*dot(n,normalize(vec3(-.45,.8,-.3)))+.16*exp(-.23*p.z);
   light+=.24*exp(-1.55*distance(p,vec3(2.13,-.93,1.05)));
   float pattern=k<.5? .018*weave:k<1.5?.075*grain:k<2.5?.088*weave:.03*grain;
   if(k>3.5 && k<4.5)light=1.12;
   vec3 an=abs(n);
   vec2 uv=an.y>.6?p.xz:(an.x>.6?p.zy:p.xy);
   vec2 tile=k<.5?vec2(0,0):k<1.5?vec2(0,.5):k<2.5?(c.b>c.r*.78?vec2(.5,0):vec2(.5,.5)):vec2(0,0);
   vec2 coord=uv*vec2(.64,.82);
   vec2 mirrored=1.-abs(mod(coord,2.)-1.);
   vec3 tex=textureGrad(surface,tile+.009+.482*mirrored,.482*dFdx(coord),.482*dFdy(coord)).rgb;
   float grainValue=dot(tex,vec3(.3,.55,.15));
   float reference=tile.y>.1?(tile.x>.1?.66:.48):(tile.x>.1?.35:.76);
   float grainTint=mix(1.,clamp(grainValue/reference,.60,1.42),hasSurface*.86);
   if(k>6.5){
     vec2 tileUV=uv*vec2(1.3,1.7)+vec2(.23,.41);
     vec2 st=1.-abs(mod(tileUV,2.)-1.);
     float grit=textureGrad(stoneMap,st,dFdx(tileUV),dFdy(tileUV)).r;
     grainTint=mix(1.,.60+.75*grit,hasStone);
   }
   float occlusion=1.-.23*exp(-3.*max(p.y+1.38,0.))*(1.-abs(n.y));
   if(n.y>.8 && p.y< -1.30 && p.x<2.85){
     vec2 nearBed=max(abs(p.xz-vec2(-1.56,2.62))-vec2(.90,1.13),0.);
     vec2 nearLamp=max(abs(p.xz-vec2(2.13,1.05))-.18,0.);
     occlusion*=1.-.27*exp(-8.*length(nearBed))-.18*exp(-8.*length(nearLamp));
   }
   gl_FragColor=vec4(c*(light+.35*pattern)*grainTint*occlusion,1.);}`});
  scene.add(new THREE.Mesh(g,mat));return {scene,solids};
}
