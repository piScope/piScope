#version 150
in vec4 vColor;
in vec3 ClipDistance0;

uniform vec3  uClipLimit1;
uniform vec3  uClipLimit2;
uniform int  uUseClip;
uniform int  uHasHL;
uniform int  uUseSolidColor;
uniform vec4  uColor;

out vec4 FragData0;
out vec4 FragData1;

void main(){
    float bias = 0.001;
    if (uUseClip == 1 || uUseClip == 3){
        if (any(lessThan(ClipDistance0, vec3(-bias))) ||
            any(greaterThan(ClipDistance0, vec3(1.0 + bias)))){
            discard;
        }
    }

    if (uUseClip == 2 || uUseClip == 3){
        float distance = dot(ClipDistance0 - vec3(0.5), uClipLimit1)
                         - uClipLimit2[0];
        if ((uClipLimit2[1] > 0.0 && distance > bias) ||
            (uClipLimit2[1] <= 0.0 && distance < -bias)){
            discard;
        }
    }

    // Not really needed, OpenGL does it anyway
    float moment1 = gl_FragCoord.z;
    float moment2 = gl_FragCoord.z * gl_FragCoord.z;
	
    // Adjusting moments (this is sort of bias per pixel) using partial derivative
    float dx = dFdx(gl_FragCoord.z);
    float dy = dFdy(gl_FragCoord.z);
    
    moment2 += 0.25*(dx*dx+dy*dy) ;
    moment1 = moment1*256*256;

    FragData0 = vec4((moment1 - 256*floor(moment1/256.))/255.,
                          floor(moment1/256)/255.,
                          moment1, moment1);
    FragData1 = vec4(gl_FragCoord.x, 1.0,
                          gl_FragCoord.z, moment2);
 			  
}