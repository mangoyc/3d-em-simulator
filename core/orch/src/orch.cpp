#include "cavity/orch/orch.h"
#include "cavity/orch/contract.h"

#include "cavity/geo/builder.h"
#include "cavity/mesh_parse/box_mesh.h"
#include "cavity/mesh_parse/parser.h"
#include "skills/adapters.h"
#include "cavity/material/builder.h"
#include "cavity/discretize/builder.h"
#include "cavity/solve/contract.h"
#include "cavity/post/contract.h"
#include "cavity/verify/contract.h"

#include <fstream>
#include <sstream>
#include <map>
#include <filesystem>

namespace cavity {
namespace orch {

namespace {
std::string trim(const std::string& s) {
    size_t a = s.find_first_not_of(" \t\r\n");
    size_t b = s.find_last_not_of(" \t\r\n");
    if (a == std::string::npos) return "";
    return s.substr(a, b - a + 1);
}
// parse an inline map body "k: v, k2: v2" into key->value.
void parse_kv(const std::string& body, std::map<std::string, std::string>& out) {
    std::istringstream iss(body);
    std::string tok;
    while (std::getline(iss, tok, ',')) {
        size_t c = tok.find(':');
        if (c == std::string::npos) continue;
        std::string k = trim(tok.substr(0, c));
        std::string v = trim(tok.substr(c + 1));
        if (!k.empty()) out[k] = v;
    }
}
} // namespace

std::vector<std::string> pipeline_order() {
    return {"geo", "mesh", "material", "discretize", "solve", "post", "verify"};
}

RunConfig parse_recipe(const std::string& text) {
    RunConfig cfg;
    std::istringstream in(text);
    std::string line;
    while (std::getline(in, line)) {
        line = trim(line);
        if (line.empty() || line[0] == '#') continue;
        size_t c = line.find(':');
        if (c == std::string::npos) continue;
        std::string key = trim(line.substr(0, c));
        std::string rest = trim(line.substr(c + 1));
        if (rest.empty() || rest[0] != '{') {
            if (key == "recipe" && !rest.empty()) cfg.name = rest;
            continue;
        }
        size_t close = rest.find('}');
        std::string body = (close == std::string::npos) ? rest.substr(1)
                                                     : rest.substr(1, close - 1);
        std::map<std::string, std::string> kv;
        parse_kv(body, kv);
        auto num = [&](const std::string& k, double dflt) {
            return kv.count(k) ? std::stod(kv[k]) : dflt;
        };
        auto inum = [&](const std::string& k, int dflt) {
            return kv.count(k) ? std::stoi(kv[k]) : dflt;
        };
        if (key == "recipe") cfg.name = kv.count("name") ? kv["name"] : cfg.name;
        else if (key == "geometry") {
            cfg.geo_type = kv.count("type") ? kv["type"] : cfg.geo_type;
            cfg.geo_w = num("w", cfg.geo_w);
            cfg.geo_h = num("h", cfg.geo_h);
            cfg.geo_d = num("d", cfg.geo_d);
        } else if (key == "mesh") {
            cfg.mesh_nx = inum("nx", cfg.mesh_nx);
            cfg.mesh_ny = inum("ny", cfg.mesh_ny);
            cfg.mesh_nz = inum("nz", cfg.mesh_nz);
        } else if (key == "solve") {
            cfg.solve_n_modes = inum("n_modes", cfg.solve_n_modes);
        } else if (key == "verify") {
            cfg.benchmark_name = kv.count("benchmark") ? kv["benchmark"] : cfg.benchmark_name;
            cfg.benchmark_mode = kv.count("mode") ? kv["mode"] : cfg.benchmark_mode;
            cfg.bench_a = num("a", cfg.bench_a);
            cfg.bench_b = num("b", cfg.bench_b);
            cfg.bench_d = num("d", cfg.bench_d);
            cfg.tol_pct = num("tol_pct", cfg.tol_pct);
        }
    }
    return cfg;
}

RunConfig parse_recipe_file(const std::string& path) {
    std::ifstream f(path);
    std::stringstream ss;
    ss << f.rdbuf();
    return parse_recipe(ss.str());
}

OrchestratorResult Orchestrator::run(const RunConfig& cfg) {
    OrchestratorResult res;
    const std::string od = cfg.out_dir;
    std::error_code ec;
    // u8path: project dir may contain non-ANSI (Chinese) chars.
    std::filesystem::create_directories(std::filesystem::u8path(od), ec);

    bool upstream = true;

    // 1) geo
    skills::SkillStatus gs; gs.name = "geo";
    geo::GeometryResult gr;
    if (cfg.geo_type == "box") {
        geo::GeometrySpec gs2;
        gs2.kind = geo::GeometrySpec::Kind::Box;
        gs2.box = {cfg.geo_w, cfg.geo_h, cfg.geo_d};
        gr = geo::GeometryBuilder().build(gs2, od, cfg.name);
    } else {
        gr.ok = false; gr.error = "only box geometry supported in reference path";
    }
    gs.ok = gr.ok; gs.artifact = gr.brep_path; if (!gr.ok) gs.error = gr.error;
    res.steps.push_back(gs);
    upstream = gr.ok;

    // 2) mesh (GPL adapter -> gmsh CLI or reference box mesher)
    skills::SkillStatus ms; ms.name = "mesh";
    mesh_parse::Mesh mesh;
    if (upstream) {
        mesh_parse::BoxMeshSpec bs{cfg.geo_w, cfg.geo_h, cfg.geo_d,
                                    cfg.mesh_nx, cfg.mesh_ny, cfg.mesh_nz};
        // gmsh_path empty -> use dependency-free reference mesher (headless)
        mesh = skills::run_mesh(bs, "" /*gmsh_path*/, od + "/mesh.msh", ms);
    } else { ms.ok = false; ms.error = "upstream failed"; }
    res.steps.push_back(ms);
    upstream = upstream && ms.ok;

    // 3) material
    skills::SkillStatus mas; mas.name = "material";
    material::MaterialLibrary lib;
    if (upstream) { lib = material::MaterialBuilder::make_default_library(); mas.ok = true; }
    else { mas.ok = false; mas.error = "upstream failed"; }
    res.steps.push_back(mas);
    upstream = upstream && mas.ok;

    // 4) discretize
    skills::SkillStatus ds; ds.name = "discretize";
    discretize::DiscretizeResult dres;
    if (upstream) {
        discretize::DiscretizeInput din;
        din.mesh = mesh; din.materials = lib; din.pec_walls = true;
        dres = discretize::Discretizer().assemble(din);
        ds.ok = dres.ok; if (!dres.ok) ds.error = dres.error;
    } else { ds.ok = false; ds.error = "upstream failed"; }
    res.steps.push_back(ds);
    upstream = upstream && ds.ok;

    // 5) solve
    skills::SkillStatus ss; ss.name = "solve";
    solve::SolveResult sres;
    if (upstream) {
        solve::SolveInput sin;
        sin.A = dres.A; sin.B = dres.B; sin.ndof = dres.ndof;
        sin.n_modes = cfg.solve_n_modes;
        sres = solve::solve(sin);   // reference or SLEPc, transparent to orch
        ss.ok = sres.ok; if (!sres.ok) ss.error = sres.error;
    } else { ss.ok = false; ss.error = "upstream failed"; }
    res.steps.push_back(ss);
    upstream = upstream && ss.ok;

    // 6) post
    skills::SkillStatus ps; ps.name = "post";
    post::PostResult pres;
    if (upstream) {
        post::PostInput pin;
        pin.solve = sres; pin.mesh = mesh; pin.discretize = dres; pin.materials = lib;
        pres = post::post_process(pin, od);
        ps.ok = pres.ok; if (!pres.ok) ps.error = pres.error;
    } else { ps.ok = false; ps.error = "upstream failed"; }
    res.steps.push_back(ps);
    upstream = upstream && ps.ok;

    // 7) verify (acceptance gate)
    skills::SkillStatus vs; vs.name = "verify";
    verify::VerifyResult vres;
    if (upstream) {
        verify::VerifyInput vin;
        vin.post = pres;
        vin.benchmark.name = cfg.benchmark_name;
        vin.benchmark.mode = cfg.benchmark_mode;
        vin.benchmark.a = cfg.bench_a; vin.benchmark.b = cfg.bench_b; vin.benchmark.d = cfg.bench_d;
        vin.tol_pct = cfg.tol_pct;
        vres = verify::verify(vin, od);
        vs.ok = vres.ok; vs.error = vres.error;
        res.gate_pass = vres.gate_pass;
    } else { vs.ok = false; vs.error = "upstream failed"; }
    res.steps.push_back(vs);

    res.ok = upstream && vs.ok;

    // orchestrator report
    std::string rpath = od + "/orchestrator_report.txt";
    std::ofstream rf(std::filesystem::u8path(rpath));
    if (rf) {
        rf << "Run: " << cfg.name << "\n";
        rf << "Overall: " << (res.ok ? "OK" : "FAIL")
            << "   Gate(TE101<" << cfg.tol_pct << "%): "
            << (res.gate_pass ? "PASS" : "FAIL") << "\n";
        rf << "Steps:\n";
        for (const auto& s : res.steps)
            rf << "  " << s.name << "  " << (s.ok ? "OK" : "FAIL")
                << "  " << (s.artifact.empty() ? "" : s.artifact)
                << (s.error.empty() ? "" : "  (" + s.error + ")") << "\n";
        res.report_path = rpath;
    }
    return res;
}

} // namespace orch
} // namespace cavity
