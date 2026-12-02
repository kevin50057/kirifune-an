#!/bin/sh
# vendor/three.module.min.js 是 three r187 只留下網站用到的那些類別的版本（esbuild 去掉沒用到的部分，約小三成）。
# src/plates.js 多用了新的 THREE.xxx 時，把名字加進下面的清單再跑一次：
#   sh tools/build_three.sh
set -e
T=$(mktemp -d); cd "$T"; npm i --silent three@0.187.0 esbuild
cat > entry.js <<'J'
export { Vector3, Vector2, ShaderMaterial, BufferAttribute, Vector4, LinearFilter, Scene, NoColorSpace, WebGLRenderTarget, NearestFilter, Mesh, DataTexture, AdditiveBlending, RGBAFormat, Float32BufferAttribute, ClampToEdgeWrapping, BufferGeometry, Points, PlaneGeometry, LinearMipmapLinearFilter, InstancedBufferAttribute, DoubleSide, WebGLRenderer, Texture, PerspectiveCamera, OrthographicCamera, NoToneMapping, InstancedBufferGeometry, HalfFloatType, Color, Matrix4, CustomBlending, OneFactor, OneMinusSrcAlphaFactor } from 'three';
J
./node_modules/.bin/esbuild entry.js --bundle --format=esm --minify --tree-shaking=true --target=es2020 --legal-comments=inline --outfile="$OLDPWD/vendor/three.module.min.js"
