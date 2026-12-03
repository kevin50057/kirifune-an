import { cameraPath } from './camera-path.js';
import * as THREE from '../vendor/three.module.min.js';

import { buildInterior } from './room-interiors.js';

// Facade positions use build_street.py's canal coordinate system, in metres.
const bays = [
  ['funami', -1, 2.26, -9.4], ['hokage', 1, 4.38, -13.5],
  ['ishine', -1, 4.32, -16.8], ['asamoya', 1, 2.15, -21.4],
];
const clamp=(x,min,max)=>Math.max(min,Math.min(max,x));
function smooth(x,min,max) {
  const t=clamp((x-min)/(max-min),0,1);
  return t*t*(3-2*t);
}

// Image coordinates run from the top left. Assign depth to the actual surfaces
// in each view, then back-project along the original lens rays.
function distanceInPhoto(name, u, v) {
  if (name === 'funami') {
    const water = 1.48 - 1.12 * smooth(v, .42, 1);
    const veranda = smooth(u, .12 + .14*v, .18 + .14*v);
    return .12 + veranda * water;
  }
  if (name === 'hokage') {
    const insideWindow = 1 - smooth(Math.hypot((u-.716)/.226, (v-.513)/.361), .93, 1.03);
    return .24 + .43*(1-Math.abs(v-.52)*1.6) + 1.12*insideWindow;
  }
  if (name === 'ishine') {
    const belowStep = smooth(u, .57-.36*v, .60-.36*v);
    return .20 + .94*(1-v) + .42*belowStep;
  }
  const window = smooth(u, .45, .56) * (1-smooth(v, .45, .62));
  return .20 + .82*(1-v) + .59*window;
}

function interior(name) {
  const mesh = new THREE.PlaneGeometry(2.7, 1.8, 64, 44);
  const pos = mesh.attributes.position, uv = mesh.attributes.uv;
  for (let i=0; i<pos.count; i++) {
    const u=uv.getX(i), v=1-uv.getY(i);
    const z=distanceInPhoto(name,u,v)*1.65;
    const spread=1+z/3.3;
    pos.setXYZ(i,(u-.5)*2.7*spread,(.5-v)*1.8*spread,-z);
  }
  mesh.computeBoundingSphere();
  return mesh;
}

export function createRoomBays(redraw,compact=false) {
  const street = new THREE.Scene(), closeup = new THREE.Scene();
  const lens = new THREE.PerspectiveCamera(36,1,.05,25);
  // Pass through the shade of the eaves, keeping the boat and the timber
  // opaque. The midpoint hides the change between the two camera spaces.
  const turnScene=new THREE.Scene(),turnCamera=new THREE.OrthographicCamera(-1,1,1,-1,0,1);
  const turn={photo:{value:null},progress:{value:0}};
  turnScene.add(new THREE.Mesh(new THREE.PlaneGeometry(2,2),new THREE.ShaderMaterial({
    transparent:true,depthWrite:false,depthTest:false,uniforms:turn,
    vertexShader:`varying vec2 st;void main(){st=uv;gl_Position=vec4(position.xy,0.,1.);}`,
    fragmentShader:`uniform sampler2D photo;uniform float progress;varying vec2 st;
      void main(){
        vec3 shade=vec3(.102,.087,.072);
        vec2 uv=.5+(st-.5)*(1.-.045*progress);
        vec3 boat=texture2D(photo,uv).rgb;
        gl_FragColor=vec4(mix(boat,shade,smoothstep(0.,.48,progress)),
                          1.-smoothstep(.48,1.,progress));
      }`
  })));
  let turning=null,turnFraction=1;
  function startTurn(to,done){
    turning={from:turnFraction,to,elapsed:0,previous:null,done};
  }
  const rooms = new Map();
  let selected = null, pan = 0, tilt = 0, dirty = true;
  const vertexShader = `varying vec2 vUv; varying vec3 vLocal; varying vec3 vEye;
    void main(){vEye=(inverse(modelViewMatrix)*vec4(0.,0.,0.,1.)).xyz;vUv=uv;vLocal=position;gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);}`;
  const haze={value:0};
  const timber = new THREE.ShaderMaterial({vertexShader,uniforms:{haze},fragmentShader:`
    varying vec2 vUv; varying vec3 vLocal;uniform float haze;
    void main(){
      float grain=.90+.06*sin(91.*vUv.y+1.7*sin(9.*vUv.x))+.04*sin(184.*vUv.y);
      gl_FragColor=vec4(mix(vec3(.235,.172,.118)*grain*(.78+.2*vLocal.y),vec3(.34,.286,.285),haze),1.);
    }`});
  // A single small indexed box supplies the sill, lintel and two returns.
  const unit=new THREE.BufferGeometry(), corners=[], coords=[], indices=[];
  const axes=[[0,1,2],[2,1,0],[0,2,1]];
  for (const [u,v,n] of axes) for(const side of [-1,1]) {
    const first=corners.length/3;
    for(const [x,y] of [[0,0],[1,0],[1,1],[0,1]]) {
      const pt=[0,0,0];pt[u]=x-.5;pt[v]=y-.5;pt[n]=side*.5;
      corners.push(...pt);coords.push(x,y);
    }
    indices.push(first,first+1,first+2,first,first+2,first+3);
  }
  unit.setAttribute('position',new THREE.Float32BufferAttribute(corners,3));
  unit.setAttribute('uv',new THREE.Float32BufferAttribute(coords,2));unit.setIndex(indices);
  timber.side=THREE.DoubleSide;

  // Interior-facing plaster catches daylight around the opening. The lower
  // rail gives a sense of the wall height below the sill on tall screens.
  const plaster=new THREE.ShaderMaterial({vertexShader,fragmentShader:`
    varying vec2 vUv; varying vec3 vLocal;
    void main(){
      vec2 pt=vLocal.xy;
      float grain=fract(sin(dot(gl_FragCoord.xy,vec2(.128,7.31)))*1731.194);
      vec2 edge=max(abs(pt)-vec2(1.35,.9),0.);
      float glow=exp(-length(edge)*1.25);
      vec3 col=mix(vec3(.104,.091,.076),vec3(.285,.243,.181),glow);
      gl_FragColor=vec4(col+(grain-.5)*.014,1.);
    }`});
  const lining=new THREE.Scene();
  for(const [x,y,w,h] of [[-2.19,.1,1.49,3],[2.19,.1,1.49,3],[0,1.31,3,.65],[0,-1.19,3,.4]]) {
    const face=new THREE.PlaneGeometry(w,h);face.translate(x,y,-.12);
    lining.add(new THREE.Mesh(face,plaster));
  }
  for(const [y,z] of [[1.85,-.09],[-1.33,-.075]]) {
    const rail=new THREE.Mesh(unit,timber);rail.scale.set(5.86,.08,.12);
    rail.position.set(0,y,z);lining.add(rail);
  }
  closeup.add(lining);
  function build([name,side,height,z]) {
    const group=new THREE.Scene();
    const uniforms={photo:{value:null},motion:{value:null},phase:{value:-1},inside:{value:0},light:{value:1},haze};
    const material=new THREE.ShaderMaterial({vertexShader,uniforms,fragmentShader:`
      varying vec2 vUv; varying vec3 vLocal; varying vec3 vEye; uniform sampler2D motion; uniform float phase;
      vec3 frameDelta(float frame,vec2 uv){
        float i=mod(frame,24.);
        vec2 cell=vec2(mod(i,4.),5.-floor(i/4.));
        return texture2D(motion,(cell*vec2(196.,132.)+2.+uv*vec2(192.,128.))/vec2(784.,792.)).rgb;
      }
      uniform sampler2D photo;uniform float light;uniform float haze;uniform float inside;
      void main(){
        if(vEye.z<.01) discard;
        vec2 opening=mix(vLocal.xy,vEye.xy,-vLocal.z/(vEye.z-vLocal.z));
        if(abs(opening.x)>1.35 || abs(opening.y)>.9) discard;
        vec2 uv=vUv;
        if(inside>.5){
          ${name==='asamoya'?'uv=vec2(.666,.547)+vUv*vec2(.328,.194);':name==='hokage'?'uv=vec2(.485,.15)+vUv*vec2(.46,.69);':name==='funami'?'uv=vec2(.22,.12)+vUv*vec2(.765,.85);':''}
        }
        vec3 view=texture2D(photo,uv).rgb;
        if(phase>=0.){
          vec3 offset=mix(frameDelta(floor(phase),uv),frameDelta(floor(phase)+1.,uv),fract(phase));
          view+=(offset-vec3(128./255.))*.25;
        }
        gl_FragColor=vec4(mix(view*light,vec3(.34,.286,.285),haze),1.);
      }`});
    const view=new THREE.Mesh(interior(name),material);
    group.add(view);
    const positions=[], frameUvs=[], frameIndices=[];
    function beam(x,y,z,width,height,depth) {
      const first=positions.length/3;
      for(let i=0;i<corners.length;i+=3) {
        positions.push(x+width*corners[i],y+height*corners[i+1],z+depth*corners[i+2]);
      }
      frameUvs.push(...coords);frameIndices.push(...indices.map(i=>first+i));
    }
    for(const sign of [-1,1]) {
      beam(sign*1.41,0,-.12,.13,2.02,.42);
      beam(0,sign*.965,-.12,2.92,.14,.42);
    }
    if(name==='asamoya'){
      for(const x of [-.84,.81])beam(x,0,.09,.050,1.84,.11);
      beam(0,.47,.08,2.72,.035,.09);
    } else if(name==='funami'){
      beam(-1.03,0,.075,.065,1.86,.12);
    }
    beam(0,-1.06,.035,3.02,.09,.32);
    const frame=new THREE.BufferGeometry();
    frame.setAttribute('position',new THREE.Float32BufferAttribute(positions,3));
    frame.setAttribute('uv',new THREE.Float32BufferAttribute(frameUvs,2));
    frame.setIndex(frameIndices);
    group.add(new THREE.Mesh(frame,timber));
    const facade=group.clone();facade.position.set(side*3.53,height,z);
    facade.rotation.y=-side*Math.PI/2;facade.scale.set(.82,.82,.115);
    facade.visible=false;street.add(facade);
    if(name==='hokage'){
      // A deep circular reveal hides the corners of the photographic plate.
      // Connect a circle to its enclosing rectangle along forty radial lines.
      const pos=[],shade=[];
      const face=(a,b,c,tone)=>{pos.push(...a,...b,...c);shade.push(tone,tone,tone);};
      const ring=(angle,r,d)=>[Math.cos(angle)*r,Math.sin(angle)*r,d];
      const outer=angle=>{
        const x=Math.cos(angle),y=Math.sin(angle);
        const t=Math.min(1.41/Math.abs(x),.97/Math.abs(y));
        return [t*x,t*y,.12];
      };
      for(let i=0;i<48;i++){
        const a=i*Math.PI/24,b=(i+1)*Math.PI/24;
        const sections=[[outer(a),outer(b),ring(a,.88,.12),ring(b,.88,.12),.79],
          [ring(a,.88,.12),ring(b,.88,.12),ring(a,.81,.17),ring(b,.81,.17),.96],
          [ring(a,.81,.17),ring(b,.81,.17),ring(a,.81,-.09),ring(b,.81,-.09),.47+.17*Math.sin(a)]];
        for(const [u,v,w,q,t] of sections){face(u,v,w,t);face(v,q,w,t);}
      }
      const g=new THREE.BufferGeometry();g.setAttribute('position',new THREE.Float32BufferAttribute(pos,3));
      g.setAttribute('tone',new THREE.Float32BufferAttribute(shade,1));
      group.add(new THREE.Mesh(g,new THREE.ShaderMaterial({side:THREE.DoubleSide,
        vertexShader:`attribute float tone;varying float light;varying vec2 xy;void main(){xy=position.xy;light=tone;gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);}`,
        fragmentShader:`varying float light;varying vec2 xy;void main(){float grain=.98+.02*sin(xy.y*117.+2.*sin(xy.x*3.));
          gl_FragColor=vec4(vec3(.38,.25,.15)*light*grain,1.);}` })));
    }
    if(name!=='hokage'){
      // Foreground foliage sits between the deep image mesh and the sill.
      // Each blade has a crease which stays visible when seen from the side.
      const pos=[],tint=[];
      function tri(a,b,c,color){pos.push(...a,...b,...c);for(let j=0;j<3;j++)tint.push(...color);}
      const willow=name==='funami',reeds=name==='ishine';
      function twig(x0,y0,x1,y1,z){
        const c=[.20,.19,.12],w=.006;
        const a=[x0-w,y0,z],b=[x0+w,y0,z],d=[x1-w*.35,y1,z],e=[x1+w*.35,y1,z];
        tri(a,b,d,c);tri(b,e,d,c);
      }
      if(willow)for(let row=0;row<4;row++){
        const x=-.89+.31*Math.sin(row*1.83);twig(x,.96,x-.24,-.14,-.31);
      }else if(!reeds)twig(-.99,.75,-.46,.40,-.32);
      const blades=willow?33:reeds?18:16;
      for(let i=0;i<blades;i++){
        const row=i%4,t=(i+.5)/blades,angle=i*2.39996;
        const x=willow?-.89+.31*Math.sin(row*1.83)-.24*t:reeds?-.86+.24*Math.sin(angle):-.91+.43*t;
        const y=willow?.89-1.02*t:reeds?-.87:.68-.24*t+.05*Math.sin(angle);
        const z=-.32-.10*Math.cos(angle);
        const dx=Math.cos(angle)*(willow?.08:reeds?.23:.11);
        const dy=willow?-.17-.09*t:reeds?.21+.29*(.5+.5*Math.cos(i*1.66)):-.08+.07*Math.sin(angle);
        const width=willow?.021:reeds?.018:.038;
        const a=[x,y,z],b=[x+dx,y+dy,z+.062];
        const l=[x+dx*.48-width,y+dy*.50,z+.023],r=[l[0]+width*2,l[1],l[2]],m=[l[0]+width,l[1],z+.065];
        const color=[.15+.04*t,.21+.07*t,.105+.035*t],sun=color.map(v=>v*1.30);
        tri(a,l,m,color);tri(m,l,b,color);tri(a,m,r,sun);tri(m,b,r,sun);
      }
      const g=new THREE.BufferGeometry();g.setAttribute('position',new THREE.Float32BufferAttribute(pos,3));
      g.setAttribute('leaf',new THREE.Float32BufferAttribute(tint,3));
      group.add(new THREE.Mesh(g,new THREE.ShaderMaterial({side:THREE.DoubleSide,
        vertexShader:`attribute vec3 leaf;varying vec3 shade;void main(){shade=leaf;gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);}`,
        fragmentShader:`varying vec3 shade;void main(){gl_FragColor=vec4(shade,1.);}` })));
    }
    group.visible=false;closeup.add(group);
    const room={name,group,facade,uniforms};
    rooms.set(name,room);
    const img=new Image();
    img.onload=()=>{
      room.poster=new THREE.Texture(img);room.poster.needsUpdate=true;
      if(room.interior)room.interior.reflection.value=room.poster;
      uniforms.photo.value=room.poster;facade.visible=true;dirty=true;redraw(room.poster);
    };
    img.src=new URL('../assets/rooms/'+name+'.webp',import.meta.url).href;
  }
  let x=0,z=3.3,eyeY=.08, phase=null, finish=null;
  let route=[];
  function landingRoute(name) {
    const upper=name==='hokage'||name==='ishine';
    const ishine=name==='ishine';
    return [[upper?6.66:6.65,upper?-1.12:-.61,ishine?3.59:name==='hokage'?2.24:3.36,ishine?1.36:name==='hokage'?1.74:1.49],
            [upper?5.59:5.42,upper?-.61:-.50,ishine?3.08:2.84,1.57],
            [upper?4.42:4.06,upper?-.15:.07,2.92,1.57],
            [2.75,.08,2.92,1.47],[1.52,.08,2.94,.88],[.48,.08,3.25,.13]];
  }
  const reduced=matchMedia('(prefers-reduced-motion: reduce)');
  function clearAt(nx,nz) {
    return nx>=-2.60 && nx<=2.60 && nz>=.32 && nz<=5.05 &&
      !selected.interior.solids.some(([a,b,c,d])=>nx>a-.19 && nx<b+.19 && nz>c-.19 && nz<d+.19);
  }
  function stepRoute() {
    const frame=phase.sample(performance.now(),reduced.matches);
    [x,eyeY,z,pan]=frame.pose;
    const upper=selected.name==='ishine'||selected.name==='hokage';
    tilt=(upper?.32:.055)*smooth(x,2.80,5.55)*(finish?-1:1);
    dirty=true;
    if(frame.done){phase=null;if(!finish)document.querySelector('#room-visit')?.classList.add('arrived');const cb=finish;finish=null;if(cb)queueMicrotask(cb);}
  }
  // Find a short path back to the door without walking through the bed or tub.
  function pathToDoor(){
    const queue=[[x,z,null]],seen=new Set();let end=null;
    for(let j=0;j<queue.length;j++){
      const node=queue[j],[px,pz]=node;
      if(Math.hypot(px-2.45,pz-2.92)<.32){end=node;break;}
      for(const [dx,dz] of [[.24,0],[0,-.24],[0,.24],[-.24,0]]){
        const nx=px+dx,nz=pz+dz,key=Math.round(nx/.24)+','+Math.round(nz/.24);
        if(!seen.has(key)&&clearAt(nx,nz)){seen.add(key);queue.push([nx,nz,node]);}
      }
    }
    const path=[];while(end){path.unshift(end);end=end[2];}
    return path.filter((p,i)=>i===0||i===path.length-1||
      (Math.abs(path[i+1][0]-p[0])>.1)!==(Math.abs(p[0]-path[i-1][0])>.1)).map(([px,pz])=>[px,.08,pz,-1.57]);
  }
  function ensure() { if (!rooms.size) bays.forEach(build); }
  function prepare(name){
    ensure();const room=rooms.get(name);
    if(!room)return;
    if(room.interior)return room;
    room.interior=buildInterior(name,texture=>{dirty=true;redraw(texture);},compact);
    room.interior.reflection.value=room.poster||null;
    room.interior.scene.visible=false;closeup.add(room.interior.scene);
    const image=new Image();
    image.onload=()=>{const map=new THREE.Texture(image);map.minFilter=THREE.LinearFilter;
      map.generateMipmaps=false;map.needsUpdate=true;room.uniforms.motion.value=map;dirty=true;redraw(map);};
    image.src=new URL('../assets/rooms/'+name+'-motion.webp',import.meta.url).href;
    return room;
  }
  const warmCamera=new THREE.PerspectiveCamera(72,.6,.05,25);
  warmCamera.position.set(.5,.08,3.25);warmCamera.lookAt(0,0,0);
  function tinyDraw(renderer,paint){
    const viewport=renderer.getViewport(new THREE.Vector4());
    const scissor=renderer.getScissor(new THREE.Vector4());
    const clipped=renderer.getScissorTest();
    try{
      renderer.setViewport(0,0,2,2);renderer.setScissor(0,0,2,2);renderer.setScissorTest(true);
      paint();
    }finally{
      renderer.setViewport(viewport);renderer.setScissor(scissor);renderer.setScissorTest(clipped);
    }
  }
  return {
    prepare,
    warm(renderer,room,backdrop){
      if(room.gpuReady)return;
      // Use the same output framebuffer as the actual walk. Three.js keys
      // programs by output colour space, including for custom materials.
      const interior=room.interior.scene;
      try{
        interior.visible=room.group.visible=true;
        closeup.background=turn.photo.value=backdrop.texture;
        tinyDraw(renderer,()=>{
          renderer.render(closeup,warmCamera);renderer.render(turnScene,turnCamera);
        });
        room.gpuReady=true;
      }finally{
        interior.visible=room.group.visible=false;
        closeup.background=turn.photo.value=null;
      }
    },
    drawStreet(renderer,camera,brightness) {
      ensure();haze.value=.24;
      for (const r of rooms.values()) r.uniforms.light.value=brightness;
      renderer.render(street,camera);
    },
    enter(name, video, backdrop) {
      ensure(); selected=rooms.get(name);
      if (!selected) return;
      prepare(name);
      selected.interior.scene.visible=true;
      selected.uniforms.inside.value=1;turn.photo.value=backdrop?.texture;closeup.background=backdrop?.texture||null;
      turnFraction=reduced.matches?1:0;if(!reduced.matches)startTurn(1);
      route=landingRoute(name);const last=route[route.length-1];[x,eyeY,z,pan]=last;tilt=0;
      phase=reduced.matches?null:cameraPath(route,name==='hokage'||name==='ishine'?3300:2950);finish=null;
      selected.group.visible=true;dirty=true;
      selected.animate=Boolean(video);
      selected.origin=performance.now();
      selected.lastTime=-1;selected.warmInterior=false;
    },
    turnToCanal(){
      if(reduced.matches)return Promise.resolve();
      return new Promise(done=>startTurn(0,done));
    },
    leave() {
      if (!selected) return;
      selected.uniforms.photo.value=selected.poster || null;
      selected.uniforms.phase.value=-1;selected.uniforms.inside.value=0;
      phase=null;finish=null;selected.interior.scene.visible=false;
      closeup.background=null;turn.photo.value=null;turning=null;
      selected.group.visible=false;
      selected=null;
    },
    aim(dx,dy) { if(phase)return;dirty=true;pan+=dx;tilt=clamp(tilt+dy,-1.05,.88); },
    walk(forward,side) {
      if(!selected||phase)return;
      const nx=x-forward*Math.sin(pan)+side*Math.cos(pan);
      const nz=z-forward*Math.cos(pan)-side*Math.sin(pan);
      if(clearAt(nx,z))x=nx;
      if(clearAt(x,nz))z=nz;
      dirty=true;
      return nx>2.60 && z>2.4 && z<3.4;
    },
    depart(cb) {
      if(reduced.matches){cb();return;}
      if(finish)return;
      const reverse=route.slice(0,4).reverse().map(([a,b,c])=>[a,b,c,-1.57]);
      const points=[[x,eyeY,z,pan],...(phase?[]:pathToDoor()),...reverse];
      if(phase)points.splice(1,points.length-1,...phase.points.slice(0,phase.index+1).reverse());
      phase=cameraPath(points,Math.min(3900,1600+points.length*165));finish=cb;dirty=true;
    },
    get active() {return Boolean(selected);},
    drawRoom(renderer,aspect) {
      const animate=selected.animate && !reduced.matches && !phase && Math.cos(pan)>0 && selected.uniforms.motion.value;
      const frame=animate?Math.floor((performance.now()-selected.origin)*.024):-1;
      if(frame!==selected.lastTime){dirty=true;selected.lastTime=frame;selected.uniforms.phase.value=frame<0?-1:(frame%144)/6;}
      if(selected.name==='asamoya'&&selected.animate&&!reduced.matches){
        const t=Math.floor((performance.now()-selected.origin)*.012)/12;
        if(t!==selected.interior.clock.value){selected.interior.clock.value=t;dirty=true;}
      }
      if(phase)stepRoute();
      if(turning){
        const now=performance.now();
        turning.elapsed+=turning.previous===null?0:Math.min(48,now-turning.previous);turning.previous=now;
        const t=reduced.matches?1:Math.min(1,turning.elapsed/650);
        turnFraction=turning.from+(turning.to-turning.from)*t*t*(3-2*t);dirty=true;
        if(t===1){turning.done?.();turning=null;}
      }
      if (!dirty && lens.aspect===aspect) return;
      dirty=false;haze.value=0;selected.uniforms.light.value=1;
      lens.aspect=aspect;
      lens.fov=aspect<.8?72:65;
      lens.position.set(x,eyeY,z);
      const viewPan=pan;
      lens.lookAt(x-Math.sin(viewPan)*Math.cos(tilt),eyeY+Math.sin(tilt),z-Math.cos(viewPan)*Math.cos(tilt)); lens.updateProjectionMatrix();
      // The boat quad covers every pixel until the dip starts revealing the
      // door. Avoid drawing the furnished room under this opaque first pass.
      if(!selected.gpuReady && !finish && turn.photo.value && turnFraction>.02 && turnFraction<=.48){
        // A quick tap may beat idle preparation. Spread the two draws across
        // opaque boat frames, keeping the first visible doorway frame light.
        if(!selected.warmInterior){
          tinyDraw(renderer,()=>renderer.render(selected.interior.scene,warmCamera));
          selected.warmInterior=true;
        }else{
          tinyDraw(renderer,()=>renderer.render(closeup,warmCamera));
          selected.gpuReady=true;
        }
      }
      if(!turn.photo.value||turnFraction>.48){
        renderer.clear();renderer.render(closeup,lens);
      }
      if(turn.photo.value && turnFraction<1){
        turn.progress.value=turnFraction;
        renderer.render(turnScene,turnCamera);
      }
    },
  };
}
