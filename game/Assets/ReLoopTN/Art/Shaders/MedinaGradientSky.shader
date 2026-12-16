Shader "ReLoopTN/MedinaGradientSky"
{
    Properties
    {
        _SkyTopColor ("Sky Top Color", Color) = (0.23, 0.56, 0.83, 1)
        _SkyHorizonColor ("Sky Horizon Color", Color) = (0.75, 0.89, 0.96, 1)
        _SkyBottomColor ("Sky Bottom Color", Color) = (0.62, 0.48, 0.32, 1)
        _HorizonSharpness ("Horizon Sharpness", Range(0.2, 8.0)) = 2.2
    }

    SubShader
    {
        Tags { "Queue"="Background" "RenderType"="Background" "PreviewType"="Skybox" }
        Cull Off
        ZWrite Off

        Pass
        {
            HLSLPROGRAM
            #pragma vertex vert
            #pragma fragment frag
            #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Core.hlsl"

            struct Attributes
            {
                float4 positionOS : POSITION;
            };

            struct Varyings
            {
                float4 positionHCS : SV_POSITION;
                float3 viewDir : TEXCOORD0;
            };

            CBUFFER_START(UnityPerMaterial)
                half4 _SkyTopColor;
                half4 _SkyHorizonColor;
                half4 _SkyBottomColor;
                float _HorizonSharpness;
            CBUFFER_END

            Varyings vert(Attributes IN)
            {
                Varyings OUT;
                OUT.positionHCS = TransformObjectToHClip(IN.positionOS.xyz);
                OUT.viewDir = IN.positionOS.xyz;
                return OUT;
            }

            half4 frag(Varyings IN) : SV_Target
            {
                float y = normalize(IN.viewDir).y;
                float upFactor = pow(saturate(y), 1.0 / max(_HorizonSharpness, 0.01));
                float downFactor = pow(saturate(-y), 1.0 / max(_HorizonSharpness, 0.01));

                half3 col = _SkyHorizonColor.rgb;
                col = lerp(col, _SkyTopColor.rgb, upFactor);
                col = lerp(col, _SkyBottomColor.rgb, downFactor);
                return half4(col, 1.0);
            }
            ENDHLSL
        }
    }
}
