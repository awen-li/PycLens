// Run only inside the RQ1 disposable worker. Never executes package code.
#include "function_reachability.h"
#include <Python.h>
#include <filesystem>
#include <iomanip>
#include <iostream>
#include <sstream>
#include <string>

static std::string json(const std::string& value) {
    std::ostringstream out;
    out << '"';
    for (unsigned char c : value) {
        if (c == '"' || c == '\\') out << '\\' << c;
        else if (c < 32)
            out << "\\u00" << std::hex << std::setw(2) << std::setfill('0') << unsigned(c);
        else out << c;
    }
    out << '"';
    return out.str();
}

int main(int argc, char** argv) {
    PyConfig config;
    PyConfig_InitIsolatedConfig(&config);
    config.site_import = 0;
    const auto runtime = std::filesystem::canonical("/proc/self/exe").parent_path() /
        ("runtime-" + std::to_string(PY_MAJOR_VERSION) + "." + std::to_string(PY_MINOR_VERSION));
    if (std::filesystem::is_directory(runtime)) {
        const auto status = PyConfig_SetBytesString(&config, &config.home, runtime.c_str());
        if (PyStatus_Exception(status)) { PyConfig_Clear(&config); return 2; }
    }
    const auto initialized = Py_InitializeFromConfig(&config);
    PyConfig_Clear(&config);
    if (PyStatus_Exception(initialized)) return 2;
    if (argc == 2 && std::string(argv[1]) == "--describe") {
        const auto magic = static_cast<unsigned long>(PyImport_GetMagicNumber());
        std::ostringstream bytes;
        for (int i = 0; i < 4; ++i)
            bytes << std::hex << std::setw(2) << std::setfill('0') << ((magic >> (8*i)) & 255);
        std::cout << "{\"magic\":" << json(bytes.str()) << ",\"python\":" << json(PY_VERSION) << "}\n";
        return 0;
    }
    if (argc == 4 && std::string(argv[1]) == "--graph") {
        try {
            std::ostringstream result;
            pyclens::writeCallGraph(argv[2], argv[3], result);
            std::cout << result.str() << '\n';
        } catch (const std::exception& error) {
            std::cout << "{\"status\":\"graph_failed\",\"error\":" << json(error.what()) << "}\n";
        }
        return 0;
    }
    return 2;
}
