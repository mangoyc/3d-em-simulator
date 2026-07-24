#ifndef CAVITY_VERIFY_CONTRACT_H
#define CAVITY_VERIFY_CONTRACT_H

#include <string>
#include <vector>
#include "cavity/post/contract.h"

namespace cavity {
namespace verify {

struct BenchmarkSpec {
    std::string name;          // e.g. "TE101_rectangular"
    std::string mode;          // e.g. "TE101" / "TM010"
    double a = 0, b = 0, d = 0;   // rectangular cavity dims (m)
    double c = 299792458.0;
};

struct VerifyInput {
    post::PostResult post;
    BenchmarkSpec benchmark;
    double tol_pct = 0.1;    // acceptance gate
};

struct ModeCheck {
    int index = 0;
    double f_computed = 0, f_analytic = 0, error_pct = 0;
    bool pass = false;
};

struct VerifyResult {
    bool ok = false;
    bool gate_pass = false;     // all checks within tol -> acceptance
    std::vector<ModeCheck> checks;
    std::string report_path;
    std::string error;
};

// Analytic rectangular cavity resonant frequency (TE/TM_mnp):
//   f = (c/2) * sqrt( (m/a)^2 + (n/b)^2 + (p/d)^2 )
double rectangular_analytic_f(const std::string& mode, double a, double b,
                             double d, double c = 299792458.0);

// Compare computed modes against the benchmark and emit a report.
VerifyResult verify(const VerifyInput& in, const std::string& out_dir);

} // namespace verify
} // namespace cavity

#endif // CAVITY_VERIFY_CONTRACT_H
