cmake_minimum_required(VERSION 3.18)
project(ComputeCheck LANGUAGES C CXX)
file(WRITE "${CMAKE_BINARY_DIR}/toolchain.txt"
    "${CMAKE_CXX_COMPILER_ID} ${CMAKE_CXX_COMPILER_VERSION}\n${CMAKE_VERSION}\n")

if(NOT CMAKE_SYSTEM_NAME STREQUAL "Linux")
    message(FATAL_ERROR "The CrispASR probe requires Linux or WSL2")
endif()

# Both binaries link to the very same CPU implementation.
set(BUILD_SHARED_LIBS OFF)
set(GGML_NATIVE OFF CACHE BOOL "")
set(GGML_OPENMP OFF CACHE BOOL "")
set(GGML_BACKEND_DL OFF CACHE BOOL "")
set(GGML_BUILD_TESTS OFF CACHE BOOL "")
set(GGML_BUILD_EXAMPLES OFF CACHE BOOL "")
set(GGML_BUILD_TOOLS OFF CACHE BOOL "")
set(GGML_CCACHE OFF CACHE BOOL "")
set(GGML_BLAS OFF CACHE BOOL "")
add_subdirectory("${GGML_DIR}" ggml EXCLUDE_FROM_ALL)

foreach(side IN ITEMS before after)
    set(root "${${side}_DIR}")
    add_executable(probe-${side}
        native/probe.cpp
        "${root}/src/cohere_v2.cpp"
        "${root}/src/core/gguf_loader.cpp"
        "${root}/src/core/mel.cpp"
        "${root}/src/align.cpp")
    target_compile_features(probe-${side} PRIVATE cxx_std_17)
    target_include_directories(probe-${side} PRIVATE
        "${root}/src" "${root}/include" "${GGML_DIR}/src")
    target_link_libraries(probe-${side} PRIVATE ggml ggml-cpu ggml-base)
    target_link_options(probe-${side} PRIVATE "LINKER:--wrap=ggml_backend_free")
    set_target_properties(probe-${side} PROPERTIES
        RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/bin")
endforeach()
