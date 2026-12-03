// Each knot is [x, eye height, z, yaw]. Distance and heading both contribute
// to travel time, so a short threshold and a long dock do not take equal time.
export function cameraPath(input, duration) {
  const points=[input[0].slice()], at=[0];
  for(const next of input.slice(1)){
    const prev=points[points.length-1], p=next.slice();
    const turn=Math.atan2(Math.sin(p[3]-prev[3]),Math.cos(p[3]-prev[3]));
    p[3]=prev[3]+turn;
    const length=Math.hypot(p[0]-prev[0],p[1]-prev[1],p[2]-prev[2],turn*.64);
    if(length<.0001)continue;
    points.push(p);at.push(at[at.length-1]+length);
  }
  const end=points.length-1,total=at[end];
  const slopes=points.map((p,i)=>p.map((value,j)=>{
    if(!i||i===end)return 0;
    const a=(value-points[i-1][j])/(at[i]-at[i-1]);
    const b=(points[i+1][j]-value)/(at[i+1]-at[i]);
    return a*b>0?2*a*b/(a+b):0;
  }));
  let elapsed=0,previous=null,segment=0;
  return {points,index:0,sample(now,instant){
    // A suspended tab or delayed texture upload must not advance the camera
    // by the entire missed interval on the next visible frame.
    elapsed+=previous===null?0:Math.min(48,Math.max(0,now-previous));previous=now;
    const t=instant?1:Math.min(1,elapsed/duration);
    if(t===1||end===0)return {pose:points[end],done:true};
    const along=t*t*(3-2*t)*total;
    while(segment<end-1 && at[segment+1]<along)segment++;
    this.index=segment;
    const width=at[segment+1]-at[segment],u=(along-at[segment])/width,v=1-u;
    const pose=points[segment].map((a,j)=>v*v*(1+2*u)*a+u*u*(3-2*u)*points[segment+1][j]
      +width*(v*v*u*slopes[segment][j]-u*u*v*slopes[segment+1][j]));
    return {pose,done:false};
  }};
}
