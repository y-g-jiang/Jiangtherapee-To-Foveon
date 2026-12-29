// DP1 Merrill standard response. Read the stored linear camera samples first,
// not the display preview. Data layout is described in color_profile.py.
@group(0) @binding(8) var<storage,read> profile:array<f32>;
fn coefficient(k:u32)->V{
    let b=k*3u;
    return V(profile[b],profile[b+1u],profile[b+2u]);
}
fn response(v:f32)->f32{
    let u0=clamp(v,0.,1.)*4095.;
    let j=u32(min(floor(u0),4094.));
    return mix(profile[64u+j],profile[65u+j],u0-f32(j));
}
fn sigma_tone(v:V)->V{return V(response(v.r),response(v.g),response(v.b));}
fn photo_luma(v:V)->f32{return dot(v,V(.2126729,.7151522,.072175));}
fn color_response(s:V)->V{
    let m=dot(s,V(1.));
    let a=(s.r-s.g)/max(m,1.e-7);
    let b=(s.b-s.g)/max(m,1.e-7);
    let y=coefficient(0u)+a*coefficient(1u)+b*coefficient(2u)+a*a*coefficient(3u)
        +a*b*coefficient(4u)+b*b*coefficient(5u)+a*a*a*coefficient(6u)
        +a*a*b*coefficient(7u)+a*b*b*coefficient(8u)+b*b*b*coefficient(9u);
    // Fade smoothly towards the original chromaticity for colors beyond the chart.
    let keep=1.-smoothstep(.73,1.,max(abs(a),abs(b)));
    return max(V(0.),mix(s*profile[30],m*y,keep));
}
fn glass(c:V,k:u32)->V{
    let y=photo_luma(c);
    if(k==0u){return c;}
    if(k==1u){
        let sat=clamp((max(c.r,max(c.g,c.b))-min(c.r,min(c.g,c.b)))/max(.05,y),0.,1.);
        let ksat=1.32-.18*sat;
        let tone=1.+.14*(2.*min(y,1.)-1.)*(1.-min(y,1.));
        return max(V(0.),mix(V(y),c,ksat)*tone);
    }
    if(k==2u){return max(V(0.),mix(V(y),c,.86)*V(1.036,1.,.946)+.035*y*clamp(1.-y,0.,1.));}
    if(k==3u){return c*V(1.122,1.008,.804);}
    if(k==4u){return c*V(.849,.996,1.162);}
    var coeff=V(.2126729,.7151522,.072175);
    switch k {
        case 6u:{coeff=V(.43,.53,.04);}
        case 7u:{coeff=V(.69,.29,.02);}
        case 8u:{coeff=V(.89,.10,.01);}
        case 9u:{coeff=V(.08,.87,.05);}
        case 10u:{coeff=V(.04,.18,.78);}
        default:{}
    }
    return V(dot(coeff,c));
}
@compute @workgroup_size(16,16)
fn grade_merrill(@builtin(global_invocation_id) g:vec3<u32>){
    let pos=I(g.xy);if(any(pos>=dim())){return;}
    let i=at(pos);let packed=result[i];
    let code=V(f32(packed.x&65535u),f32(packed.x>>16u),f32(packed.y&65535u));
    let rawv=(code-u.v[30].xyz)/(u.v[23].xyz-u.v[30].xyz);
    let row1=V(u.v[14].w,u.v[15].w,u.v[16].w);
    let row2=V(u.v[21].w,u.v[23].w,u.v[25].w);
    let orig=V(dot(u.v[31].xyz,rawv),dot(row1,rawv),dot(row2,rawv));
    let x=max(V(0.),orig);
    var mapped=x;
    var strength=profile[31];
    var gain=1.;
    if(profile[37]<.5){
        let y=color_response(x);
        let ratio=clamp(photo_luma(y)/max(1.e-8,photo_luma(x)),.5,2.5);
        mapped=mix(x,y/ratio,strength);
        gain=mix(profile[30],ratio,strength);
        if(profile[38]<.5){gain/=profile[30];}
    }
    let temp=profile[35];let tint=profile[36];
    let wb=exp2(V(.34*temp+.12*tint,-.14*tint,-.34*temp+.12*tint));
    mapped*=wb;
    let toned=mix(mapped,sigma_tone(mapped*gain),profile[32]);
    let f=glass(toned,u32(profile[33]));
    let result_rgb=mix(orig,mix(toned,f,profile[34]),u.v[20].z);
    let output=xform(result_rgb,11u)*(u.v[23].xyz-u.v[30].xyz)+u.v[30].xyz;
    let rgb=vec3<u32>(clamp(round(output),V(0.),V(65535.)));
    result[i]=vec2<u32>(rgb.x|(rgb.y<<16u),rgb.z);
}