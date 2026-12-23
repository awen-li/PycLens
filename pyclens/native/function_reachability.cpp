#include "function_reachability.h"
#include "api/package.h"
#include <fstream>
#include <iomanip>
#include <map>
#include <set>
#include <sstream>
#include <stdexcept>

namespace pyclens {
namespace {
std::string json(const std::string& value) {
    std::ostringstream out;
    out << '"';
    for (unsigned char c : value) {
        if (c == '"' || c == '\\') out << '\\' << c;
        else if (c < 32) out << "\\u00" << std::hex << std::setw(2) << std::setfill('0') << unsigned(c);
        else out << c;
    }
    out << '"';
    return out.str();
}

void nameCode(cpygraph::bytecode::LoadedCodeObject& code, const std::string& name) {
    code.module_name = name;
    for (auto& nested : code.nested) nameCode(nested, name);
}
}

void writeCallGraph(const std::string& manifest, const std::string& entries,
                    std::ostream& output) {
    using namespace cpygraph;
    auto loader = bytecode::CodeObjectLoaderFactory::forCurrentRuntime();
    std::ifstream input(manifest);
    if (!input) throw std::runtime_error("cannot open module manifest");
    std::vector<package::LoadedModule> modules;
    std::map<std::string, std::size_t> occurrence;
    std::map<std::size_t, std::string> failures;
    std::string line;
    std::set<std::size_t> ordinals;
    while (std::getline(input, line)) {
        std::istringstream row(line);
        std::size_t ordinal;
        std::string module, path, extra;
        int is_package;
        if (!(row >> ordinal >> module >> path >> is_package) || row >> extra ||
            (is_package != 0 && is_package != 1)) throw std::runtime_error("invalid module manifest");
        if (occurrence.count(module) || !ordinals.insert(ordinal).second)
            throw std::runtime_error("ambiguous module identity");
        occurrence[module] = ordinal;
        try {
            auto code = loader->load(path);
            nameCode(code, module);
            modules.push_back({module, path, is_package != 0, std::move(code)});
        } catch (const std::exception& error) {
            failures[ordinal] = error.what();
        }
    }
    const package::LoadedPackage loaded("/", std::move(modules), std::string(loader->version()));
    const auto analysis = package::PackageAnalyzer().analyze(loaded);
    std::vector<CodeObjectId> roots, function_entries;
    std::map<std::string, std::vector<CodeObjectId>> identities;
    std::map<CodeObjectId, std::string> names;
    for (const auto& code : analysis.codeObjects()) {
        // Older CPython versions may lack co_qualname; retain lexical ownership.
        auto qualified = code.qualname;
        if (qualified.empty()) qualified = code.parent == 0 ? "<module>" :
            (analysis.codeObject(code.parent).parent == 0 ? code.name : names.at(code.parent) + "." + code.name);
        names[code.id] = qualified;
        identities[code.module_name + ":" + qualified].push_back(code.id);
        if (!code.parent) roots.push_back(code.id);
    }
    std::ifstream entry_file(entries);
    if (!entry_file) throw std::runtime_error("cannot open entry manifest");
    std::vector<std::string> unresolved_entries;
    while (std::getline(entry_file, line)) {
        auto found = identities.find(line);
        if (found == identities.end() || found->second.size() != 1) unresolved_entries.push_back(line);
        else {
            roots.push_back(found->second.front());
            function_entries.push_back(found->second.front());
        }
    }
    package::PackageAnalysisObservations observations;
    const auto graph = package::OnTheFlyCallGraphAnalyzer().analyze(analysis, function_entries, &observations);
    std::set<CodeObjectId> eager;
    for (const auto& edge : observations.eager_code_executions) eager.insert(edge.target);
    output << "{\"schema\":\"pyclens-call-graph-v1\",\"status\":\"ok\","
           << "\"root_policy\":\"all_supplied_module_initializers_plus_declared_functions\",\"nodes\":[";
    bool first = true;
    std::map<std::string, std::size_t> code_ordinals;
    for (const auto& code : analysis.codeObjects()) {
        if (!first) output << ',';
        first = false;
        output << "{\"id\":" << code.id << ",\"member_ordinal\":" << occurrence.at(code.module_name)
               << ",\"code_ordinal\":" << code_ordinals[code.module_name]++
               << ",\"module\":" << json(code.module_name) << ",\"qualname\":" << json(names.at(code.id))
               << ",\"kind\":" << json(!code.parent ? "module_initializer" : eager.count(code.id) ? "eager_body" : "callable_code") << '}';
    }
    output << "],\"roots\":[";
    first = true;
    for (const auto id : roots) { if (!first) output << ','; first = false; output << id; }
    output << "],\"edges\":[";
    first = true;
    for (const auto& edge : graph.graph.edges()) {
        if (!first) output << ',';
        first = false;
        output << "{\"caller\":" << edge.caller << ",\"site\":" << edge.site << ",\"kind\":\"call\",\"target\":";
        if (edge.target) output << edge.target->code;
        else output << "null";
        output << '}';
    }
    for (const auto& edge : observations.eager_code_executions) {
        if (!first) output << ',';
        first = false;
        output << "{\"caller\":" << edge.source << ",\"target\":" << edge.target
               << ",\"kind\":\"eager_execution\",\"instruction_index\":" << edge.instruction_index << '}';
    }
    output << "],\"decode_failures\":[";
    first = true;
    for (const auto& item : failures) {
        if (!first) output << ',';
        first = false;
        output << "{\"member_ordinal\":" << item.first << ",\"error\":" << json(item.second) << '}';
    }
    output << "],\"unresolved_entries\":[";
    first = true;
    for (const auto& item : unresolved_entries) { if (!first) output << ','; first = false; output << json(item); }
    output << "],\"call_graph_coverage\":" << static_cast<unsigned>(graph.call_graph_coverage)
           << ",\"analyzed_code_objects\":" << graph.analyzed_code_object_count << '}';
}
}
