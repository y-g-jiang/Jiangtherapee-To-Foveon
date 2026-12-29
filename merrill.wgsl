// Jiangtherapee-To-Foveon. Linear signal throughout; only chromatic base samples
// use the optional 7/8 grid. All full pixels retain their original centres.
struct Params { v:array<vec4<f32>,32> }
@group(0) @binding(0) var<uniform> u:Params;
@group(0) @binding(1) var<storage,read> raw:array<u32>;
@group(0) @binding(2) var<storage,read_write> layers:array<vec4<f32>>;
@group(0) @binding(3) var<storage,read_write> clean:array<vec4<f32>>;
@group(0) @binding(4) var<storage,read_write> down:array<vec4<f32>>;
@group(0) @binding(5) var<storage,read_write> low:array<vec4<f32>>;
@group(0) @binding(6) var<storage,read_write> base:array<vec4<f32>>;
@group(0) @binding(7) var<storage,read_write> result:array<vec2<u32>>;
alias I=vec2<i32>;
alias F=vec2<f32>;
alias V=vec3<f32>;
fn dim()->I{return I(u.v[0].xy);}
fn small()->I{return I(u.v[0].zw);}
fn at(p:I)->u32{let z=clamp(p,I(0),dim()-1);return u32(z.y*dim().x+z.x);}
fn cell(p:I)->u32{let z=clamp(p,I(0),small()-1);return u32(z.y*small().x+z.x);}
fn xform(c:V,b:u32)->V{return V(dot(c,u.v[b].xyz),dot(c,u.v[b+1u].xyz),dot(c,u.v[b+2u].xyz));}
fn raw16(i:u32)->f32{return f32((raw[i>>1u]>>((i&1u)*16u))&65535u);}
fn bidx(p:I)->u32{return u32((p.x&1)+2*(p.y&1));}
fn mosaic(p:I)->f32{
    let n=dim()-1;
    let q=n-abs(n-abs(p));
    let t=bidx(q);
    return (raw16(at(q))-u.v[2][t])/(u.v[3][t]-u.v[2][t]);
}
// Bayer 5x5 linear correction with an adjustable low-gradient green preference.
fn demosaic(p:I)->V{
    let x=I(1,0);let y=I(0,1);
    let v=mosaic(p);
    let a=mosaic(p-x);let b=mosaic(p+x); let c=mosaic(p-y);let d=mosaic(p+y);
    let h=a+b; let t=c+d;
    let e=mosaic(p-x*2)+mosaic(p+x*2);
    let f=mosaic(p-y*2)+mosaic(p+y*2);
    let g=mosaic(p-x-y)+mosaic(p+x+y)+mosaic(p-x+y)+mosaic(p+x-y);
    let k=u32(u.v[4][bidx(p)]);
    if(k==1u){
        let hx=(5.*v+4.*h-e-g+0.5*f)*0.125;
        let hy=(5.*v+4.*t-f-g+0.5*e)*0.125;
        return select(V(hy,v,hx),V(hx,v,hy),u.v[4][bidx(p+x)]==0.);
    }
    let gh=0.5*h+0.25*(2.*v-e);let gv=0.5*t+0.25*(2.*v-f);
    let dx=abs(a-b)+abs(2.*v-e)+0.0005;let dy=abs(c-d)+abs(2.*v-f)+0.0005;
    let green=mix(gh,gv,mix(0.5,dx*dx/(dx*dx+dy*dy),u.v[24].x));
    let opposite=(6.*v+2.*g-1.5*(e+f))*0.125;
    return select(V(opposite,green,v),V(v,green,opposite),k==0u);
}
fn lum(c:V)->f32{return dot(max(c,V(0.)),u.v[17].xyz);}
fn var3(p:V)->V{return max(V(0.00001),u.v[14].xyz+u.v[15].xyz*abs(p)+u.v[16].xyz*p*p);}
@compute @workgroup_size(16,16)
fn unpack(@builtin(global_invocation_id) g:vec3<u32>){
    let p=I(g.xy);if(any(p>=dim())){return;} let i=at(p);let j=i*3u;
    let mode=u.v[1].x;
    var v:V;
    if(mode>=2.){
        v=V(bitcast<f32>(raw[j]),bitcast<f32>(raw[j+1u]),bitcast<f32>(raw[j+2u]));
        if(mode==3.){v=xform(v,5u);}
    }else{
        var cam:V;
        if(mode==1.){cam=demosaic(p);}else{
            cam=(V(raw16(j),raw16(j+1u),raw16(j+2u))-u.v[2].xyz)/(u.v[3].xyz-u.v[2].xyz);
        }
        v=xform(cam,5u);
    }
    v*=u.v[1].y*u.v[1].z;
    layers[i]=vec4<f32>(v,lum(v));
}
@compute @workgroup_size(16,16)
fn despck(@builtin(global_invocation_id) g:vec3<u32>){
    let p=I(g.xy);if(any(p>=dim())){return;}let i=at(p);
    var v=layers[i].xyz;
    if(u.v[18].x>0.){
        var amin=V(1e20); var amax=V(-1e20); var total=V(0.);
        for(var y=-1;y<=1;y++){for(var x=-1;x<=1;x++){
            if(x==0 && y==0){continue;}
            let q=layers[at(p+I(x,y))].xyz;
            amin=min(amin,q);amax=max(amax,q);total+=q;
        }}
        let mean=(total-amin-amax)/6.;
        let residual=v-mean;
        let common_jt=V(residual.y+residual.z,residual.x+residual.z,residual.x+residual.y)*0.5;
        let outside=max(v-amax,amin-v);
        let err=abs(residual-common_jt);
        let limit=u.v[18].y*sqrt(var3(mean));
        let flag=(outside>limit*0.5)&(err>limit);
        let good=select(V(1.),V(0.),flag);
        let count=dot(good,V(1.));
        if(count>0.){v=mix(v,select(v,mean+dot(residual,good)/count,flag),u.v[18].x);}
    }
    clean[i]=vec4<f32>(v,lum(v));
}
fn fetch(p:I,s:bool)->V{
    if(s){return low[cell(p)].xyz;}return clean[at(p)].xyz;
}
fn bilinear(point:I,s:bool)->V{
    // Integer phases prevent fractional-coordinate drift at band boundaries.
    let k=i32(8.*u.v[1].w);let frac_from=select(8,k,s);let frac_to=select(k,8,s);
    let den=2*frac_to;
    let num=(point*2+1)*frac_from-frac_to;
    let p=(num+den)/den-1;let f=F(num-p*den)/f32(den);
    let a=mix(fetch(p,s),fetch(p+I(1,0),s),f.x);
    let b=mix(fetch(p+I(0,1),s),fetch(p+I(1,1),s),f.x);
    return mix(a,b,f.y);
}
@compute @workgroup_size(16,16)
fn reduce(@builtin(global_invocation_id) g:vec3<u32>){
    let p=I(g.xy);if(any(p>=small())){return;}
    let c=bilinear(p,false);
    down[cell(p)]=vec4<f32>(c,lum(c));
}
@compute @workgroup_size(16,16)
fn smooth_jt(@builtin(global_invocation_id) g:vec3<u32>){
    let p=I(g.xy);if(any(p>=small())){return;}
    let i=cell(p);let c=down[i].xyz;
    let den=u.v[18].z; var rad=i32(u.v[18].w);
    if(den<=0. || rad==0){low[i]=down[i];return;}
    let iv=V(1.417592406/(den*den))/var3(c);
    let d=u.v[25].x;
    if(d>0. && rad==4 && abs(down[cell(p+I(1,0))].w-down[cell(p-I(1,0))].w)+abs(down[cell(p+I(0,1))].w-down[cell(p-I(0,1))].w)>d){rad=3;}
    var total=V(0.);var w=0.;
    for(var y=-rad;y<=rad;y++){
        let step=select(1,2,rad>3);
        for(var x=-rad+select(0,(y+rad)&1,step==2);x<=rad;x+=step){
            let q=down[cell(p+I(x,y))].xyz;
            let delta=q-c;let key=round(dot(delta*delta,iv)+1.5e-8);
            if(key<2048.){
                let weight=exp(-key*(8./2047.)-u.v[25].y*f32(x*x+y*y));
                total+=q*weight;w+=weight;
            }
        }
    }
    let v=total/max(w,1e-10);low[i]=vec4<f32>(v,lum(v));
}
fn direction(p:I,d:I,c:f32)->F{
    let l=clean[at(p-d)].w;let r=clean[at(p+d)].w;
    let diff=abs(l-r)+abs(l+r-2.*c);
    let strength=u.v[19].x;
    let w=1./(1.+diff*diff/(strength*strength));
    return F((l+r)*.5*w,w);
}
fn gain(r:f32,k:f32)->f32{
    if(r>=1.){return 1.+k*(r-1.);}
    return 1./(1.+k*(1./max(r,1e-8)-1.));
}
fn apply_contrast(inL:f32,flt:f32,slow:V,orig:V)->vec4<f32>{
    let eps=u.v[17].w;let b=max(dot(slow,u.v[17].xyz),0.);
    let a=(inL+eps)/(b+eps);
    let w=(flt+eps)/(b+eps);
    let ratio=mix(a,w,u.v[19].z);
    let stage=u.v[20].x;
    let k=select(u.v[19].w,1.,stage==3.);
    let bg=xform(slow,8u);
    var v=bg*gain(ratio,k);
    if(stage==0. || stage==1.){v=xform(orig,8u);}
    if(stage==2.){v=bg;}
    let mono=min(32767.,dot(max(bg,V(0.)),V(1.))*gain(w,u.v[20].w));
    return vec4<f32>(v,mono);
}
@compute @workgroup_size(16,16)
fn restore(@builtin(global_invocation_id) g:vec3<u32>){
    let p=I(g.xy);if(any(p>=dim())){return;}
    let i=at(p);
    let src=clean[i];
    var slow=src.xyz;
    if(u.v[18].z>0. && u.v[18].w>0.){
        slow=mix(src.xyz,bilinear(p,true),u.v[25].z);
    }
    let c=src.w;
    let filtered=direction(p,I(1,0),c)+direction(p,I(0,1),c)
                +direction(p,I(1,1),c)+direction(p,I(-1,1),c);
    let flt=mix(c,(c+filtered.x)/(1.+filtered.y),u.v[19].y);
    base[i]=apply_contrast(c,flt,slow,select(src.xyz,layers[i].xyz,u.v[20].x==0.));
}
fn detail(p:I)->f32{
    var s=0.;
    for(var y=-1;y<=1;y++){for(var x=-1;x<=1;x++){s+=base[at(p+I(x,y))].w;}}
    let res=base[at(p)].w-s/9.;
    let q=clamp(trunc(4.*res+.5),-32768.,32767.)*.25;
    return sign(q)*max(0.,abs(q)-u.v[21].x);
}
fn sharpen(orig:V,res:f32)->V{
    let z=max(orig,V(0.));let mass=dot(z,V(1.));
    let lim=min(mass*u.v[21].y,u.v[21].z);
    let change=clamp(res*u.v[20].y,-lim,lim);
    return z*(1.+change/max(mass,0.000001));
}
@compute @workgroup_size(16,16)
fn finish(@builtin(global_invocation_id) g:vec3<u32>){
    let p=I(g.xy);if(any(p>=dim())){return;}
    let i=at(p);let stage=u.v[20].x;
    var v=base[i].xyz;
    if(stage>=5. && u.v[20].y>0.){v=sharpen(v,detail(p));}
    if(stage>=6.){
        let lay=xform(v,26u)*1.0009775;
        let hot=dot(lay,V(.03125,.03125,.9375));
        let flat=dot(lay,V(.25,.5,.25));
        let desat=clamp((hot-u.v[22].x)/u.v[22].y,0.,1.)*u.v[22].z;
        v=mix(v,V(flat),desat);
        let gray=dot(v,V(.2126,.7152,.0722));
        v=mix(V(gray),v,u.v[22].w);
        v*=u.v[29].xyz;
    }
    v=mix(xform(layers[i].xyz,8u),v,u.v[20].z);
    let normalized=xform(v/u.v[1].y,11u);
    let code=normalized*(u.v[23].xyz-u.v[30].xyz)+u.v[30].xyz;
    let rgb=vec3<u32>(clamp(round(code),V(0.),V(65535.)));
    result[i]=vec2<u32>(rgb.x|(rgb.y<<16u),rgb.z);
}
// Test entrypoints replay previously captured, measured intermediate arrays.
@compute @workgroup_size(16,16)
fn test_ratio(@builtin(global_invocation_id) g:vec3<u32>){
    let p=I(g.xy);if(any(p>=dim())){return;}let i=at(p);
    let items=layers[i];let vals=clean[i];
    let den=max(0.,dot(vals.xyz,u.v[17].xyz))+u.v[17].w;
    let r=mix((lum(items.xyz)+u.v[17].w)/den,(items.w+u.v[17].w)/den,u.v[19].z);
    base[i]=vec4<f32>(down[i].xyz*gain(r,u.v[19].w),gain(r,u.v[19].w));
}
@compute @workgroup_size(16,16)
fn test_sharp(@builtin(global_invocation_id) g:vec3<u32>){
    let p=I(g.xy);if(any(p>=dim())){return;}let i=at(p);
    base[i]=vec4<f32>(sharpen(layers[i].xyz,layers[i].w*.25),0.);
}
