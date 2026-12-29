// The desktop display reads the already quantized DNG samples in place.
// Only the preview requests this pass. 16-bit exports use the original graph.
@compute @workgroup_size(16,16)
fn desktop_display(@builtin(global_invocation_id) g:vec3<u32>){
    let p=I(g.xy); if(any(p>=dim())){return;}
    let i=at(p);let code=result[i];
    let rgb=V(f32(code.x&65535u),f32(code.x>>16u),f32(code.y&65535u));
    let v=(rgb-u.v[30].xyz)/(u.v[23].xyz-u.v[30].xyz);
    let row1=V(u.v[14].w,u.v[15].w,u.v[16].w);
    let row2=V(u.v[21].w,u.v[23].w,u.v[25].w);
    let c=clamp(V(dot(u.v[31].xyz,v),dot(row1,v),dot(row2,v)),V(0.),V(1.));
    let s=select(1.055*pow(c,V(1./2.4))-0.055,c*12.92,c<=V(0.0031308));
    let q=vec3<u32>(round(clamp(s,V(0.),V(1.))*255.));
    result[i]=vec2<u32>(q.x|(q.y<<8u)|(q.z<<16u)|0xff000000u,0u);
}