#!/bin/sh
# Builds ggml-vulkan.dll for Windows from llama.cpp b13070 plus b13070-vulkan-fa-gemm64.patch,
# as a drop-in for the same file in the official win-vulkan release zip.
# Runs inside a container (debian:sid, whose glslc is new enough for the dot2 shaders):
#   docker run --rm -v "$PWD":/p:ro -v /some/out:/out debian:sid sh /p/build_win_vulkan_dll.sh /out
set -eu
OUT=${1:?out dir}; HERE=$(cd "$(dirname "$0")" && pwd)
apt-get update -qq && apt-get install -y -qq --no-install-recommends git ca-certificates cmake make g++ \
  g++-mingw-w64-x86-64-posix mingw-w64-tools glslc libvulkan-dev spirv-headers >/dev/null
W=/work; mkdir -p $W && cd $W
git clone -q --depth 1 --branch b13070 https://github.com/ggml-org/llama.cpp src
cd src && git apply "$HERE/b13070-vulkan-fa-gemm64.patch"
# import library for vulkan-1.dll from the function names in the headers
mkdir -p $W/vk && { echo "LIBRARY vulkan-1.dll"; echo EXPORTS; grep -rhoE 'VKAPI_CALL vk[A-Za-z0-9]+' /usr/include/vulkan/vulkan_core.h /usr/include/vulkan/vulkan_win32.h | awk '{print $2}' | sort -u; } > $W/vk/vulkan-1.def
x86_64-w64-mingw32-dlltool -d $W/vk/vulkan-1.def -l $W/vk/libvulkan-1.dll.a
mkdir -p $W/vk/include && cp -r /usr/include/vulkan /usr/include/vk_video /usr/include/spirv $W/vk/include/
cmake -S . -B build -DCMAKE_SYSTEM_NAME=Windows -DCMAKE_C_COMPILER=x86_64-w64-mingw32-gcc-posix \
  -DCMAKE_CXX_COMPILER=x86_64-w64-mingw32-g++-posix -DCMAKE_BUILD_TYPE=Release \
  -DBUILD_SHARED_LIBS=ON -DGGML_BACKEND_DL=ON -DGGML_CPU=OFF -DGGML_VULKAN=ON -DGGML_OPENMP=OFF \
  -DLLAMA_BUILD_TESTS=OFF -DLLAMA_BUILD_EXAMPLES=OFF -DLLAMA_BUILD_TOOLS=OFF -DLLAMA_BUILD_SERVER=OFF -DLLAMA_CURL=OFF \
  -DVulkan_INCLUDE_DIR=$W/vk/include -DVulkan_LIBRARY=$W/vk/libvulkan-1.dll.a -DVulkan_GLSLC_EXECUTABLE=/usr/bin/glslc \
  -DCMAKE_SHARED_LINKER_FLAGS="-s -static -static-libgcc -static-libstdc++ -Wl,--exclude-libs,libgcc.a:libgcc_eh.a:libstdc++.a:libwinpthread.a:libpthread.a" \
  -DCMAKE_MODULE_LINKER_FLAGS="-s -static -static-libgcc -static-libstdc++" \
  -DCMAKE_FIND_ROOT_PATH_MODE_PROGRAM=NEVER > $OUT/cmake.log 2>&1
# SPIRV-Headers adds the host /usr/include, which must not reach the Windows compiler
grep -rlE -e '-(isystem |I)/usr/include( |$)' build | xargs -r sed -i -E 's#-(isystem |I)/usr/include( |$)#\2#g'
cmake --build build --target ggml-vulkan -j"$(nproc)" > $OUT/build.log 2>&1
D=$(find build -name 'ggml-vulkan.dll' | head -1); cp "$D" $OUT/
x86_64-w64-mingw32-objdump -p $OUT/ggml-vulkan.dll > $OUT/objdump.txt; grep "DLL Name" $OUT/objdump.txt > $OUT/imports.txt
sha256sum $OUT/ggml-vulkan.dll
