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
    const z=distanceInPhoto(name,u,v);
    const spread=1+z/3.3;
    pos.setXYZ(i,(u-.5)*2.7*spread,(.5-v)*1.8*spread,-z);
  }
  mesh.computeBoundingSphere();
  return mesh;
}

export function createRoomBays(redraw) {
  const street = new THREE.Scene(), closeup = new THREE.Scene();
  const lens = new THREE.PerspectiveCamera(36,1,.05,25);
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
    const uniforms={photo:{value:null},light:{value:1},haze};
    const material=new THREE.ShaderMaterial({vertexShader,uniforms,fragmentShader:`
      varying vec2 vUv; varying vec3 vLocal; varying vec3 vEye; uniform sampler2D photo;uniform float light;uniform float haze;
      void main(){
        if(vEye.z<.01) discard;
        vec2 opening=mix(vLocal.xy,vEye.xy,-vLocal.z/(vEye.z-vLocal.z));
        if(abs(opening.x)>1.35 || abs(opening.y)>.9) discard;
        gl_FragColor=vec4(mix(texture2D(photo,vUv).rgb*light,vec3(.34,.286,.285),haze),1.);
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
    beam(0,-1.06,.035,3.02,.09,.32);
    const frame=new THREE.BufferGeometry();
    frame.setAttribute('position',new THREE.Float32BufferAttribute(positions,3));
    frame.setAttribute('uv',new THREE.Float32BufferAttribute(frameUvs,2));
    frame.setIndex(frameIndices);
    group.add(new THREE.Mesh(frame,timber));
    const facade=group.clone();facade.position.set(side*3.53,height,z);
    facade.rotation.y=-side*Math.PI/2;facade.scale.set(.82,.82,.115);
    facade.visible=false;street.add(facade);
    group.visible=false;closeup.add(group);
    const room={name,group,facade,uniforms};
    rooms.set(name,room);
    const img=new Image();
    img.onload=()=>{
      room.poster=new THREE.Texture(img);room.poster.needsUpdate=true;
      uniforms.photo.value=room.poster;facade.visible=true;dirty=true;redraw();
    };
    img.src=new URL('../assets/rooms/'+name+'.webp',import.meta.url).href;
  }
  let x=0,z=3.3,eyeY=.08, phase=null, clock=0, finish=null;
  let route=[];
  function landingRoute(name) {
    const upper=name==='hokage'||name==='ishine';
    return [[upper?7.7:6.65,upper?-2.36:-.61,2.0,1.04],
            [upper?6.55:5.42,upper?-2.14:-.50,2.92,1.57],
            [upper?4.87:4.06,upper?-1.02:.07,2.92,1.57],
            [2.75,.08,2.92,1.47],[1.52,.08,2.94,.88],[.48,.08,3.25,.13]];
  }
  const reduced=matchMedia('(prefers-reduced-motion: reduce)');
  function clearAt(nx,nz) {
    return nx>=-2.60 && nx<=2.60 && nz>=.32 && nz<=5.05 &&
      !selected.interior.solids.some(([a,b,c,d])=>nx>a-.19 && nx<b+.19 && nz>c-.19 && nz<d+.19);
  }
  function stepRoute() {
    const t=reduced.matches?1:Math.min(1,(performance.now()-clock)/phase.duration);
    const f=t*t*(3-2*t)*(phase.points.length-1), i=Math.min(Math.floor(f),phase.points.length-2);
    const a=phase.points[i],b=phase.points[i+1],u=f-i;
    x=a[0]+(b[0]-a[0])*u;eyeY=a[1]+(b[1]-a[1])*u;z=a[2]+(b[2]-a[2])*u;
    pan=a[3]+Math.atan2(Math.sin(b[3]-a[3]),Math.cos(b[3]-a[3]))*u;
    dirty=true;
    if(t===1){phase=null;const cb=finish;finish=null;if(cb)queueMicrotask(cb);}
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
  return {
    drawStreet(renderer,camera,brightness) {
      ensure();haze.value=.24;
      for (const r of rooms.values()) r.uniforms.light.value=brightness;
      renderer.render(street,camera);
    },
    enter(name, video, backdrop) {
      ensure(); selected=rooms.get(name);
      if (!selected) return;
      if(!selected.interior){selected.interior=buildInterior(name,()=>{dirty=true;redraw();});closeup.add(selected.interior.scene);}
      selected.interior.scene.visible=true;
      if(backdrop){closeup.background=new THREE.Texture(backdrop);closeup.background.needsUpdate=true;}
      route=landingRoute(name);const last=route[route.length-1];[x,eyeY,z,pan]=last;tilt=0;
      phase=reduced.matches?null:{points:route,duration:2600};clock=performance.now();finish=null;
      selected.group.visible=true;dirty=true;
      selected.video=video;
      if (video) {
        selected.live=new THREE.Texture(video);
        selected.live.minFilter=THREE.LinearFilter;selected.live.generateMipmaps=false;
        selected.lastTime=-1;
      }
    },
    leave() {
      if (!selected) return;
      selected.uniforms.photo.value=selected.poster || null;
      selected.live?.dispose();
      selected.live=selected.video=null;
      phase=null;finish=null;selected.interior.scene.visible=false;
      closeup.background?.dispose();closeup.background=null;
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
      if(phase){const index=Math.min(3,Math.max(0,route.findIndex(p=>p[0]<=x)));points.splice(1,points.length-1,...route.slice(0,index+1).reverse());}
      phase={points,duration:Math.min(3400,1250+points.length*145)};clock=performance.now();finish=cb;dirty=true;
    },
    get active() {return Boolean(selected);},
    drawRoom(renderer,aspect) {
      if (selected.video?.readyState >= 2 && selected.lastTime !== selected.video.currentTime) {
        dirty=true;selected.uniforms.photo.value=selected.live;selected.live.needsUpdate=true;selected.lastTime=selected.video.currentTime;
      }
      if(phase)stepRoute();
      if (!dirty && lens.aspect===aspect) return;
      dirty=false;haze.value=0;selected.uniforms.light.value=1;
      lens.aspect=aspect;
      lens.fov=aspect<.8?72:65;
      lens.position.set(x,eyeY,z);
      lens.lookAt(x-Math.sin(pan)*Math.cos(tilt),eyeY+Math.sin(tilt),z-Math.cos(pan)*Math.cos(tilt)); lens.updateProjectionMatrix();
      renderer.clear();renderer.render(closeup,lens);
    },
  };
}
