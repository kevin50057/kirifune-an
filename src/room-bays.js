import * as THREE from '../vendor/three.module.min.js';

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
  for(const [x,y,w,h] of [[-4,0,5.1,16],[4,0,5.1,16],[0,4.99,3,8],[0,-4.99,3,8]]) {
    const face=new THREE.PlaneGeometry(w,h);face.translate(x,y,-.12);
    lining.add(new THREE.Mesh(face,plaster));
  }
  for(const [y,z] of [[1.85,-.09],[-1.33,-.075]]) {
    const rail=new THREE.Mesh(unit,timber);rail.scale.set(12,.08,.12);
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
  function ensure() { if (!rooms.size) bays.forEach(build); }
  return {
    drawStreet(renderer,camera,brightness) {
      ensure();haze.value=.24;
      for (const r of rooms.values()) r.uniforms.light.value=brightness;
      renderer.render(street,camera);
    },
    enter(name, video) {
      ensure(); selected=rooms.get(name);
      if (!selected) return;
      selected.group.visible=true;pan=tilt=0;dirty=true;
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
      selected.group.visible=false;
      selected=null;
    },
    aim(x,y) { dirty=true;pan=clamp(x,-1,1); tilt=clamp(y,-1,1); },
    get active() {return Boolean(selected);},
    drawRoom(renderer,aspect) {
      if (selected.video?.readyState >= 2 && selected.lastTime !== selected.video.currentTime) {
        dirty=true;selected.uniforms.photo.value=selected.live;selected.live.needsUpdate=true;selected.lastTime=selected.video.currentTime;
      }
      if (!dirty && lens.aspect===aspect) return;
      dirty=false;haze.value=0;selected.uniforms.light.value=1;
      lens.aspect=aspect;
      const distance=3.3;
      // Keep the whole opening inside even a portrait screen. Moving closer on
      // wide screens reveals the timber returns at the peripheral viewing angles.
      lens.fov=2*Math.atan(Math.max(1.17,1.43/aspect)/distance)*180/Math.PI;
      lens.position.set(pan*.39,tilt*.20,distance);
      lens.lookAt(0,0,-.6); lens.updateProjectionMatrix();
      renderer.clear();renderer.render(closeup,lens);
    },
  };
}
