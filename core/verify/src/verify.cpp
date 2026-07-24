#include "cavity/verify/contract.h"

#include <cmath>
#include <fstream>
#include <filesystem>

namespace cavity {
namespace verify {

double rectangular_analytic_f(const std::string& mode, double a, double b,
                             double d, double c) {
    int m = 0, n = 0, p = 0;
    int seen = 0;
    for (char ch : mode) {
        if (ch >= '0' && ch <= '9' && seen < 3) {
            if (seen == 0) m = ch - '0';
            if (seen == 1) n = ch - '0';
            if (seen == 2) p = ch - '0';
            ++seen;
        }
    }
    double sum = (m / a) * (m / a) + (n / b) * (n / b) + (p / d) * (p / d);
    return (c / 2.0) * std::sqrt(sum);
}

VerifyResult verify(const VerifyInput& in, const std::string& out_dir) {
    VerifyResult res;
    if (in.post.modes.empty()) { res.error = "no post modes to verify"; return res; }

    double f_analytic = rectangular_analytic_f(
        in.benchmark.mode, in.benchmark.a, in.benchmark.b, in.benchmark.d,
        in.benchmark.c);

    // match the computed mode closest in frequency to the benchmark
    int best = 0;
    double best_d = 1e300;
    for (size_t i = 0; i < in.post.modes.size(); ++i) {
        double dd = std::fabs(in.post.modes[i].f - f_analytic);
        if (dd < best_d) { best_d = dd; best = (int)i; }
    }

    ModeCheck chk;
    chk.index = best;
    chk.f_computed = in.post.modes[(size_t)best].f;
    chk.f_analytic = f_analytic;
    chk.error_pct = (f_analytic > 0)
        ? std::fabs(chk.f_computed - f_analytic) / f_analytic * 100.0 : 0.0;
    chk.pass = chk.error_pct <= in.tol_pct;
    res.checks.push_back(chk);

    res.gate_pass = chk.pass;
    res.ok = true;

    std::error_code ec;
    // u8path: project dir may contain non-ANSI (Chinese) chars; a narrow
    // create_directories/ofstream would fail to open the path on Windows.
    std::filesystem::create_directories(std::filesystem::u8path(out_dir), ec);
    std::string path = out_dir + "/verify_report.txt";
    std::ofstream f(std::filesystem::u8path(path));
    if (f) {
        f << "Benchmark: " << in.benchmark.name << " (" << in.benchmark.mode << ")\n";
        f << "  a=" << in.benchmark.a << " b=" << in.benchmark.b
           << " d=" << in.benchmark.d << "\n";
        f << "  f_analytic = " << f_analytic << " Hz\n";
        f << "  f_computed = " << chk.f_computed << " Hz (mode " << best << ")\n";
        f << "  error      = " << chk.error_pct << " %  (tol " << in.tol_pct << "%)\n";
        f << "  GATE       = " << (chk.pass ? "PASS" : "FAIL") << "\n";
        res.report_path = path;
    }
    return res;
}

} // namespace verify
} // namespace cavity
