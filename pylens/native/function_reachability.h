#pragma once
#include <iosfwd>
#include <string>

namespace pyclens {
// Explicit immutable bytecode modules; no source discovery or compilation.
void writeCallGraph(const std::string& manifest, const std::string& entries,
                    std::ostream& output);
}
