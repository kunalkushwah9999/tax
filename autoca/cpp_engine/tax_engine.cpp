// AutoCA v2 — Ultra-Fast Exact-Integer (__int128 Paise) Indian Income Tax Engine
// Zero floating-point arithmetic anywhere on money values.
// Supports FY 2025-26 (AY 2026-27, ITA 1961) with ITA 2025 section references.
// Status: DRAFT_UNAPPROVED (0/30 golden & 0/12 ITR independent CA approvals).
//
// Modes:
//   ./tax_engine --params params_fy2526.json                 (one JSON on stdin -> JSON on stdout)
//   ./tax_engine --params params_fy2526.json --daemon        (persistent NDJSON stdin -> stdout)
//   ./tax_engine --params params_fy2526.json --bench N       (in-process benchmark of N DUAL runs)

#include <algorithm>
#include <array>
#include <cctype>
#include <chrono>
#include <cstdint>
#include <cstdlib>
#include <fstream>
#include <iostream>
#include <limits>
#include <map>
#include <sstream>
#include <string>
#include <string_view>
#include <utility>
#include <vector>

namespace autoca {

// __extension__ silences -pedantic warning on GCC 128-bit integer type.
__extension__ using i128 = __int128;

constexpr i128 PAISE = 100;
constexpr i128 ZERO = 0;

constexpr size_t MAX_JSON_BYTES = 1024 * 1024;
constexpr size_t MAX_JSON_DEPTH = 32;
constexpr size_t MAX_JSON_NODES = 50000;

inline i128 abs128(i128 x) { return x < 0 ? -x : x; }

inline i128 max128(i128 a, i128 b) { return a > b ? a : b; }
inline i128 min128(i128 a, i128 b) { return a < b ? a : b; }

inline i128 clamp0(i128 x) { return x > 0 ? x : 0; }

// Exact integer multiply by basis points (10000 bps = 100%).
// round_half_up=false -> truncate toward zero (ROUND_DOWN / statutory floor for positive).
// round_half_up=true  -> round half up (standard ROUND_HALF_UP for slabs/cess/tax).
inline i128 mul_bps(i128 amount_paise, int64_t bps, bool round_half_up = true) {
    if (amount_paise == 0 || bps == 0) return 0;
    bool neg = (amount_paise < 0) ^ (bps < 0);
    i128 a = abs128(amount_paise);
    i128 b = abs128(static_cast<i128>(bps));
    i128 prod = a * b;
    i128 q = prod / 10000;
    if (round_half_up) {
        i128 r = prod % 10000;
        if (r >= 5000) q += 1;
    }
    return neg ? -q : q;
}

inline i128 mul_frac_down(i128 amount_paise, i128 num, i128 den) {
    if (den <= 0 || amount_paise == 0 || num == 0) return 0;
    bool neg = (amount_paise < 0) ^ (num < 0);
    i128 q = (abs128(amount_paise) * abs128(num)) / den;
    return neg ? -q : q;
}

// Section 288A: truncate paise first, then round to nearest Rs 10 (last digit >= 5 rounds up).
inline i128 round_288a(i128 paise) {
    if (paise <= 0) return 0;
    i128 rupees = paise / PAISE;
    i128 rem = rupees % 10;
    if (rem >= 5) rupees += (10 - rem);
    else rupees -= rem;
    return rupees * PAISE;
}

// Section 288B: round tax payable/refund to nearest Rs 10 (ignore paise, last digit >= 5 up).
// Note: match LIABILITY_FY2526 / ITD utility rule: drop paise, >=5 up else down.
inline i128 round_288b(i128 paise) {
    if (paise <= 0) return 0;
    i128 rupees = paise / PAISE;
    i128 rem = rupees % 10;
    if (rem >= 5) rupees += (10 - rem);
    else rupees -= rem;
    return rupees * PAISE;
}

// Rule 119A: round base down to multiple of Rs 100 for 234A/234B/234C interest.
inline i128 floor_100(i128 paise) {
    if (paise <= 0) return 0;
    i128 rupees = paise / PAISE;
    return (rupees / 100) * 100 * PAISE;
}

inline std::string fmt_money(i128 paise) {
    bool neg = paise < 0;
    i128 a = neg ? -paise : paise;
    i128 rs = a / PAISE;
    i128 ps = a % PAISE;
    std::string rstr;
    if (rs == 0) {
        rstr = "0";
    } else {
        while (rs > 0) {
            rstr.push_back(static_cast<char>('0' + static_cast<int>(rs % 10)));
            rs /= 10;
        }
        std::reverse(rstr.begin(), rstr.end());
    }
    std::string out;
    out.reserve(rstr.size() + 5);
    if (neg && (a != 0)) out.push_back('-');
    out += rstr;
    out.push_back('.');
    int p = static_cast<int>(ps);
    out.push_back(static_cast<char>('0' + (p / 10)));
    out.push_back(static_cast<char>('0' + (p % 10)));
    return out;
}

// Strict parser: "-?(0|[1-9][0-9]{0,16})(\.[0-9]{1,2})?" -> exact __int128 paise.
inline bool parse_money_str(std::string_view sv, i128& out) {
    if (sv.empty() || sv.size() > 24) return false;
    size_t i = 0;
    bool neg = false;
    if (sv[i] == '-') {
        neg = true;
        i++;
        if (i >= sv.size()) return false;
    }
    if (sv[i] == '0' && i + 1 < sv.size() && std::isdigit(static_cast<unsigned char>(sv[i + 1]))) {
        return false; // reject leading zeros
    }
    i128 rs = 0;
    size_t int_digits = 0;
    while (i < sv.size() && std::isdigit(static_cast<unsigned char>(sv[i]))) {
        if (++int_digits > 17) return false;
        rs = rs * 10 + (sv[i] - '0');
        i++;
    }
    if (int_digits == 0) return false;
    i128 ps = 0;
    if (i < sv.size()) {
        if (sv[i] != '.') return false;
        i++;
        if (i >= sv.size()) return false;
        size_t frac = 0;
        while (i < sv.size() && std::isdigit(static_cast<unsigned char>(sv[i]))) {
            if (++frac > 2) return false;
            ps = ps * 10 + (sv[i] - '0');
            i++;
        }
        if (i != sv.size() || frac == 0) return false;
        if (frac == 1) ps *= 10;
    }
    i128 val = rs * PAISE + ps;
    out = neg ? -val : val;
    return true;
}

// Minimal strict JSON DOM (no floats allowed for numbers; duplicate keys rejected).
struct JsonVal {
    enum class Kind { Null, Bool, Int, Str, Arr, Obj };
    Kind kind = Kind::Null;
    bool bval = false;
    int64_t ival = 0;
    std::string sval;
    std::vector<JsonVal> aval;
    std::vector<std::pair<std::string, JsonVal>> oval;

    bool is_null() const { return kind == Kind::Null; }
    bool is_bool() const { return kind == Kind::Bool; }
    bool is_int() const { return kind == Kind::Int; }
    bool is_str() const { return kind == Kind::Str; }
    bool is_arr() const { return kind == Kind::Arr; }
    bool is_obj() const { return kind == Kind::Obj; }

    const JsonVal* get(std::string_view key) const {
        if (kind != Kind::Obj) return nullptr;
        for (const auto& kv : oval) {
            if (kv.first == key) return &kv.second;
        }
        return nullptr;
    }

    std::string get_str(std::string_view key, const std::string& def = "") const {
        const JsonVal* v = get(key);
        if (v && v->is_str()) return v->sval;
        return def;
    }

    bool get_bool(std::string_view key, bool def = false) const {
        const JsonVal* v = get(key);
        if (v && v->is_bool()) return v->bval;
        return def;
    }

    int64_t get_int(std::string_view key, int64_t def = 0) const {
        const JsonVal* v = get(key);
        if (v && v->is_int()) return v->ival;
        return def;
    }

    bool get_money(std::string_view key, i128& out, std::string& err, bool required = false) const {
        const JsonVal* v = get(key);
        if (!v || v->is_null()) {
            if (required) {
                err = "Missing required money field: " + std::string(key);
                return false;
            }
            out = 0;
            return true;
        }
        if (!v->is_str()) {
            err = "Money field must be decimal string (no float): " + std::string(key);
            return false;
        }
        if (!parse_money_str(v->sval, out)) {
            err = "Invalid money string at " + std::string(key) + ": " + v->sval;
            return false;
        }
        return true;
    }
};

class JsonParser {
public:
    explicit JsonParser(std::string_view src) : s_(src) {}

    bool parse(JsonVal& out, std::string& err) {
        if (s_.size() > MAX_JSON_BYTES) {
            err = "INPUT_TOO_LARGE: exceeds byte limit";
            return false;
        }
        if (s_.size() >= 3 && static_cast<unsigned char>(s_[0]) == 0xEF &&
            static_cast<unsigned char>(s_[1]) == 0xBB && static_cast<unsigned char>(s_[2]) == 0xBF) {
            err = "INPUT_BAD_JSON: UTF-8 BOM not allowed";
            return false;
        }
        skip_ws();
        if (!parse_value(out, 1, err)) return false;
        skip_ws();
        if (pos_ != s_.size()) {
            err = "INPUT_BAD_JSON: trailing characters";
            return false;
        }
        return true;
    }

private:
    std::string_view s_;
    size_t pos_ = 0;
    size_t nodes_ = 0;

    void skip_ws() {
        while (pos_ < s_.size()) {
            char c = s_[pos_];
            if (c == ' ' || c == '\t' || c == '\n' || c == '\r') pos_++;
            else break;
        }
    }

    bool parse_hex4(uint32_t& code) {
        if (pos_ + 4 > s_.size()) return false;
        code = 0;
        for (int i = 0; i < 4; i++) {
            char c = s_[pos_++];
            code <<= 4;
            if (c >= '0' && c <= '9') code |= static_cast<uint32_t>(c - '0');
            else if (c >= 'a' && c <= 'f') code |= static_cast<uint32_t>(10 + c - 'a');
            else if (c >= 'A' && c <= 'F') code |= static_cast<uint32_t>(10 + c - 'A');
            else return false;
        }
        return true;
    }

    static void append_utf8(std::string& dst, uint32_t cp) {
        if (cp <= 0x7F) {
            dst.push_back(static_cast<char>(cp));
        } else if (cp <= 0x7FF) {
            dst.push_back(static_cast<char>(0xC0 | (cp >> 6)));
            dst.push_back(static_cast<char>(0x80 | (cp & 0x3F)));
        } else if (cp <= 0xFFFF) {
            dst.push_back(static_cast<char>(0xE0 | (cp >> 12)));
            dst.push_back(static_cast<char>(0x80 | ((cp >> 6) & 0x3F)));
            dst.push_back(static_cast<char>(0x80 | (cp & 0x3F)));
        } else {
            dst.push_back(static_cast<char>(0xF0 | (cp >> 18)));
            dst.push_back(static_cast<char>(0x80 | ((cp >> 12) & 0x3F)));
            dst.push_back(static_cast<char>(0x80 | ((cp >> 6) & 0x3F)));
            dst.push_back(static_cast<char>(0x80 | (cp & 0x3F)));
        }
    }

    bool parse_string(std::string& out, std::string& err) {
        if (pos_ >= s_.size() || s_[pos_] != '"') {
            err = "INPUT_BAD_JSON: expected string";
            return false;
        }
        pos_++;
        out.clear();
        while (pos_ < s_.size()) {
            char c = s_[pos_++];
            if (c == '"') return true;
            if (static_cast<unsigned char>(c) < 0x20) {
                err = "INPUT_BAD_JSON: unescaped control character";
                return false;
            }
            if (c == '\\') {
                if (pos_ >= s_.size()) {
                    err = "INPUT_BAD_JSON: truncated escape";
                    return false;
                }
                char esc = s_[pos_++];
                switch (esc) {
                    case '"': out.push_back('"'); break;
                    case '\\': out.push_back('\\'); break;
                    case '/': out.push_back('/'); break;
                    case 'b': out.push_back('\b'); break;
                    case 'f': out.push_back('\f'); break;
                    case 'n': out.push_back('\n'); break;
                    case 'r': out.push_back('\r'); break;
                    case 't': out.push_back('\t'); break;
                    case 'u': {
                        uint32_t cp = 0;
                        if (!parse_hex4(cp)) { err = "INPUT_BAD_JSON: invalid unicode escape"; return false; }
                        if (cp >= 0xD800 && cp <= 0xDBFF && pos_ + 2 <= s_.size() && s_[pos_] == '\\' && s_[pos_ + 1] == 'u') {
                            pos_ += 2;
                            uint32_t low = 0;
                            if (!parse_hex4(low) || low < 0xDC00 || low > 0xDFFF) {
                                err = "INPUT_BAD_JSON: invalid surrogate pair";
                                return false;
                            }
                            cp = 0x10000 + (((cp - 0xD800) << 10) | (low - 0xDC00));
                        }
                        append_utf8(out, cp);
                        break;
                    }
                    default: err = "INPUT_BAD_JSON: invalid escape sequence"; return false;
                }
            } else {
                out.push_back(c);
            }
        }
        err = "INPUT_BAD_JSON: unterminated string";
        return false;
    }

    bool parse_value(JsonVal& out, size_t depth, std::string& err) {
        if (++nodes_ > MAX_JSON_NODES) {
            err = "INPUT_TOO_LARGE: node limit exceeded";
            return false;
        }
        if (depth > MAX_JSON_DEPTH) {
            err = "INPUT_TOO_DEEP: nesting depth exceeded";
            return false;
        }
        skip_ws();
        if (pos_ >= s_.size()) {
            err = "INPUT_BAD_JSON: unexpected EOF";
            return false;
        }
        char c = s_[pos_];
        if (c == 'n') {
            if (s_.substr(pos_, 4) == "null") { pos_ += 4; out.kind = JsonVal::Kind::Null; return true; }
            err = "INPUT_BAD_JSON: invalid literal";
            return false;
        }
        if (c == 't') {
            if (s_.substr(pos_, 4) == "true") { pos_ += 4; out.kind = JsonVal::Kind::Bool; out.bval = true; return true; }
            err = "INPUT_BAD_JSON: invalid literal";
            return false;
        }
        if (c == 'f') {
            if (s_.substr(pos_, 5) == "false") { pos_ += 5; out.kind = JsonVal::Kind::Bool; out.bval = false; return true; }
            err = "INPUT_BAD_JSON: invalid literal";
            return false;
        }
        if (c == '"') {
            out.kind = JsonVal::Kind::Str;
            return parse_string(out.sval, err);
        }
        if (c == '[') {
            pos_++;
            out.kind = JsonVal::Kind::Arr;
            skip_ws();
            if (pos_ < s_.size() && s_[pos_] == ']') { pos_++; return true; }
            while (pos_ < s_.size()) {
                JsonVal elem;
                if (!parse_value(elem, depth + 1, err)) return false;
                out.aval.push_back(std::move(elem));
                skip_ws();
                if (pos_ >= s_.size()) break;
                if (s_[pos_] == ']') { pos_++; return true; }
                if (s_[pos_] != ',') { err = "INPUT_BAD_JSON: expected ',' or ']'"; return false; }
                pos_++;
            }
            err = "INPUT_BAD_JSON: unterminated array";
            return false;
        }
        if (c == '{') {
            pos_++;
            out.kind = JsonVal::Kind::Obj;
            skip_ws();
            if (pos_ < s_.size() && s_[pos_] == '}') { pos_++; return true; }
            while (pos_ < s_.size()) {
                skip_ws();
                std::string k;
                if (!parse_string(k, err)) return false;
                for (const auto& existing : out.oval) {
                    if (existing.first == k) {
                        err = "INPUT_DUPLICATE_KEY: " + k;
                        return false;
                    }
                }
                skip_ws();
                if (pos_ >= s_.size() || s_[pos_] != ':') { err = "INPUT_BAD_JSON: expected ':'"; return false; }
                pos_++;
                JsonVal val;
                if (!parse_value(val, depth + 1, err)) return false;
                out.oval.emplace_back(std::move(k), std::move(val));
                skip_ws();
                if (pos_ >= s_.size()) break;
                if (s_[pos_] == '}') { pos_++; return true; }
                if (s_[pos_] != ',') { err = "INPUT_BAD_JSON: expected ',' or '}'"; return false; }
                pos_++;
            }
            err = "INPUT_BAD_JSON: unterminated object";
            return false;
        }
        if (c == '-' || (c >= '0' && c <= '9')) {
            size_t start = pos_;
            if (s_[pos_] == '-') pos_++;
            if (pos_ >= s_.size() || !std::isdigit(static_cast<unsigned char>(s_[pos_]))) {
                err = "INPUT_BAD_JSON: invalid number";
                return false;
            }
            if (s_[pos_] == '0' && pos_ + 1 < s_.size() && std::isdigit(static_cast<unsigned char>(s_[pos_ + 1]))) {
                err = "INPUT_BAD_JSON: leading zero in number";
                return false;
            }
            while (pos_ < s_.size() && std::isdigit(static_cast<unsigned char>(s_[pos_]))) pos_++;
            if (pos_ < s_.size() && (s_[pos_] == '.' || s_[pos_] == 'e' || s_[pos_] == 'E')) {
                err = "INPUT_FLOAT_NOT_ALLOWED: decimal/exponent numeric literal rejected";
                return false;
            }
            std::string_view nsv = s_.substr(start, pos_ - start);
            int64_t iv = 0;
            bool neg = nsv[0] == '-';
            size_t k = neg ? 1 : 0;
            for (; k < nsv.size(); k++) {
                int d = nsv[k] - '0';
                if (iv > (std::numeric_limits<int64_t>::max() - d) / 10) {
                    err = "INPUT_BAD_JSON: integer overflow";
                    return false;
                }
                iv = iv * 10 + d;
            }
            out.kind = JsonVal::Kind::Int;
            out.ival = neg ? -iv : iv;
            return true;
        }
        err = "INPUT_BAD_JSON: unexpected token";
        return false;
    }
};

// Fast JSON string escaper.
inline void j_str(std::string& out, std::string_view sv) {
    out.push_back('"');
    for (unsigned char c : sv) {
        switch (c) {
            case '"': out += "\\\""; break;
            case '\\': out += "\\\\"; break;
            case '\b': out += "\\b"; break;
            case '\f': out += "\\f"; break;
            case '\n': out += "\\n"; break;
            case '\r': out += "\\r"; break;
            case '\t': out += "\\t"; break;
            default:
                if (c < 0x20) {
                    static constexpr char hex[] = "0123456789abcdef";
                    out += "\\u00";
                    out.push_back(hex[(c >> 4) & 0xF]);
                    out.push_back(hex[c & 0xF]);
                } else {
                    out.push_back(static_cast<char>(c));
                }
        }
    }
    out.push_back('"');
}

inline void j_kv_str(std::string& out, std::string_view k, std::string_view v, bool comma = true) {
    j_str(out, k);
    out.push_back(':');
    j_str(out, v);
    if (comma) out.push_back(',');
}

inline void j_kv_money(std::string& out, std::string_view k, i128 paise, bool comma = true) {
    j_str(out, k);
    out.push_back(':');
    out.push_back('"');
    out += fmt_money(paise);
    out.push_back('"');
    if (comma) out.push_back(',');
}

inline void j_kv_bool(std::string& out, std::string_view k, bool v, bool comma = true) {
    j_str(out, k);
    out.push_back(':');
    out += (v ? "true" : "false");
    if (comma) out.push_back(',');
}

inline void j_kv_int(std::string& out, std::string_view k, int64_t v, bool comma = true) {
    j_str(out, k);
    out.push_back(':');
    out += std::to_string(v);
    if (comma) out.push_back(',');
}

// ---------- Parameterized Statutory Config (loaded from params_fy2526.json) ----------
struct Slab {
    bool unbounded = false;
    i128 up_to = 0; // paise
    int64_t rate_bps = 0;
};

struct SurchargeBand {
    i128 above = 0; // paise
    int64_t rate_new_bps = 0;
    int64_t rate_old_bps = 0;
};

struct Params {
    std::string period;
    std::string ay;
    std::string act = "ITA_1961";
    int64_t age_ref_year = 2026;
    std::string default_filing_date = "2026-07-20";
    std::string default_due_non_audit = "2026-07-31";
    std::string default_due_non_audit_biz = "2026-08-31";
    std::string default_due_audit = "2026-10-31";
    std::string belated_deadline = "2026-12-31";
    std::string revised_deadline = "2027-03-31";
    std::string fy_end_date = "2026-03-31";
    // Salary
    i128 std_ded_new = 0, std_ded_old = 0, pt_cap_old = 0;
    int64_t hra_metro_bps = 0, hra_non_metro_bps = 0, hra_rent_floor_bps = 0;
    std::vector<std::string> hra_metro_cities = {"MUMBAI", "DELHI", "KOLKATA", "CHENNAI"};
    // House property
    int64_t hp_std_ded_bps = 0;
    i128 hp_sop_enh = 0, hp_sop_basic = 0, hp_inter_cap_old = 0, hp_inter_cap_new = 0;
    // Business
    i128 b44ad_std = 0, b44ad_dig = 0, b44ada_std = 0, b44ada_dig = 0;
    int64_t b44ad_cash_thr_bps = 0, b44ad_dig_bps = 0, b44ad_cash_bps = 0;
    int64_t b44ada_cash_thr_bps = 0, b44ada_bps = 0;
    i128 b44ab_std = 0, b44ab_dig = 0, b44ab_prof = 0;
    // Capital gains
    int64_t stcg_111a_bps = 0, ltcg_112a_bps = 0, ltcg_112_no_idx_bps = 0, ltcg_112_idx_bps = 0, vda_bps = 0;
    bool buyback_as_cg = false;
    i128 ltcg_112a_exempt = 0, cap_54_54f = 0, cap_54ec = 0;
    int64_t cii_sell = 376;
    std::map<int64_t, int64_t> cii;
    // Other sources
    i128 fp_cap_new = 0, fp_cap_old = 0, gift_thr = 0, agri_thr = 0;
    int64_t fp_num = 1, fp_den = 3, win_115bb_bps = 0, win_115bbj_bps = 0;
    // Deductions
    i128 cap_80c = 0, cap_80ccd1b = 0, cap_80d_sb = 0, cap_80d_ss = 0, cap_80d_pb = 0, cap_80d_ps = 0, cap_80d_prev = 0;
    i128 cap_80eeb = 0, cap_80tta = 0, cap_80ttb = 0, cap_80u_norm = 0, cap_80u_sev = 0;
    i128 cap_80ddb_norm = 0, cap_80ddb_sen = 0, cap_80gg_mo = 0, cash_80g_lim = 0;
    int64_t rate_80ccd2_new_bps = 0, rate_80ccd2_old_govt_bps = 0, rate_80ccd2_old_priv_bps = 0;
    // Slabs & surcharge
    std::vector<Slab> slabs_new, slabs_old_b60, slabs_old_sen, slabs_old_sup;
    i128 reb_new_lim = 0, reb_new_max = 0, reb_old_lim = 0, reb_old_max = 0;
    int64_t cess_bps = 0, sc_cap_special_bps = 0;
    std::vector<SurchargeBand> sc_bands;
    // Compliance
    i128 c234b_min_tax = 0, c234f_high = 0, c234f_low = 0, c234f_thr = 0;
    int64_t c234b_thr_bps = 0, c234_rate_bps = 0, c244a_rate_bps = 0, c244a_min_ref_bps = 0;
    int64_t q1_tgt_bps = 0, q1_safe_bps = 0, q2_tgt_bps = 0, q2_safe_bps = 0, q3_tgt_bps = 0, q4_tgt_bps = 0;
};

static bool load_slabs(const JsonVal* arr, std::vector<Slab>& out, std::string& err) {
    if (!arr || !arr->is_arr() || arr->aval.empty()) { err = "Invalid slabs array"; return false; }
    out.clear();
    for (const auto& item : arr->aval) {
        Slab sl;
        const JsonVal* up = item.get("up_to");
        if (!up || up->is_null()) {
            sl.unbounded = true;
        } else if (up->is_str() && parse_money_str(up->sval, sl.up_to)) {
            sl.unbounded = false;
        } else {
            err = "Invalid slab up_to";
            return false;
        }
        sl.rate_bps = item.get_int("rate_bps", -1);
        if (sl.rate_bps < 0) { err = "Invalid slab rate_bps"; return false; }
        out.push_back(sl);
    }
    return true;
}

static bool load_params_file(const std::string& path, Params& p, std::string& err) {
    std::ifstream ifs(path);
    if (!ifs) { err = "Cannot open params file: " + path; return false; }
    std::stringstream ss;
    ss << ifs.rdbuf();
    std::string json_buf = ss.str();
    JsonVal root;
    JsonParser parser(json_buf);
    if (!parser.parse(root, err) || !root.is_obj()) {
        if (err.empty()) err = "params root must be object";
        return false;
    }
    p.period = root.get_str("period");
    p.ay = root.get_str("assessment_year");
    p.act = root.get_str("act", "ITA_1961");
    p.age_ref_year = root.get_int("age_ref_year", 2026);
    p.default_filing_date = root.get_str("default_filing_date", "2026-07-20");
    p.default_due_non_audit = root.get_str("default_due_date_non_audit", std::to_string(p.age_ref_year) + "-07-31");
    p.default_due_non_audit_biz = root.get_str("default_due_date_non_audit_business", std::to_string(p.age_ref_year) + "-08-31");
    p.default_due_audit = root.get_str("default_due_date_audit", std::to_string(p.age_ref_year) + "-10-31");
    p.belated_deadline = root.get_str("belated_deadline", std::to_string(p.age_ref_year) + "-12-31");
    p.revised_deadline = root.get_str("revised_deadline", std::to_string(p.age_ref_year + 1) + "-03-31");
    p.fy_end_date = root.get_str("fy_end_date", std::to_string(p.age_ref_year) + "-03-31");

    const JsonVal* sal = root.get("salary");
    const JsonVal* hp = root.get("house_property");
    const JsonVal* biz = root.get("business");
    const JsonVal* cg = root.get("capital_gains");
    const JsonVal* os = root.get("other_sources");
    const JsonVal* ded = root.get("deductions");
    const JsonVal* sl = root.get("slabs");
    const JsonVal* cmp = root.get("compliance");
    const JsonVal* cii = root.get("cii_table");
    if (!sal || !hp || !biz || !cg || !os || !ded || !sl || !cmp || !cii) {
        err = "Missing required section in params JSON";
        return false;
    }

    if (!sal->get_money("standard_deduction_new", p.std_ded_new, err, true) ||
        !sal->get_money("standard_deduction_old", p.std_ded_old, err, true) ||
        !sal->get_money("professional_tax_cap_old", p.pt_cap_old, err, true)) return false;
    p.hra_metro_bps = sal->get_int("hra_metro_bps");
    p.hra_non_metro_bps = sal->get_int("hra_non_metro_bps");
    p.hra_rent_floor_bps = sal->get_int("hra_rent_floor_bps");
    if (const JsonVal* hmc = sal->get("hra_metro_cities"); hmc && hmc->is_arr() && !hmc->aval.empty()) {
        p.hra_metro_cities.clear();
        for (const auto& c : hmc->aval) {
            if (!c.is_str()) continue;
            std::string cu;
            cu.reserve(c.sval.size());
            for (unsigned char ch : c.sval) {
                cu.push_back((ch >= 'a' && ch <= 'z') ? static_cast<char>(ch - 'a' + 'A') : static_cast<char>(ch));
            }
            if (!cu.empty()) p.hra_metro_cities.push_back(cu);
        }
    }

    p.hp_std_ded_bps = hp->get_int("standard_deduction_bps");
    if (!hp->get_money("sop_interest_cap_enhanced_old", p.hp_sop_enh, err, true) ||
        !hp->get_money("sop_interest_cap_basic_old", p.hp_sop_basic, err, true) ||
        !hp->get_money("inter_head_loss_cap_old", p.hp_inter_cap_old, err, true) ||
        !hp->get_money("inter_head_loss_cap_new", p.hp_inter_cap_new, err, true)) return false;

    if (!biz->get_money("sec_44ad_limit_standard", p.b44ad_std, err, true) ||
        !biz->get_money("sec_44ad_limit_digital", p.b44ad_dig, err, true) ||
        !biz->get_money("sec_44ada_limit_standard", p.b44ada_std, err, true) ||
        !biz->get_money("sec_44ada_limit_digital", p.b44ada_dig, err, true) ||
        !biz->get_money("sec_44ab_audit_standard", p.b44ab_std, err, true) ||
        !biz->get_money("sec_44ab_audit_digital", p.b44ab_dig, err, true) ||
        !biz->get_money("sec_44ab_prof_audit", p.b44ab_prof, err, true)) return false;
    p.b44ad_cash_thr_bps = biz->get_int("sec_44ad_cash_threshold_bps");
    p.b44ad_dig_bps = biz->get_int("sec_44ad_rate_digital_bps");
    p.b44ad_cash_bps = biz->get_int("sec_44ad_rate_cash_bps");
    p.b44ada_cash_thr_bps = biz->get_int("sec_44ada_cash_threshold_bps");
    p.b44ada_bps = biz->get_int("sec_44ada_rate_bps");

    p.stcg_111a_bps = cg->get_int("stcg_111a_rate_bps");
    p.ltcg_112a_bps = cg->get_int("ltcg_112a_rate_bps");
    p.ltcg_112_no_idx_bps = cg->get_int("ltcg_112_no_index_rate_bps");
    p.ltcg_112_idx_bps = cg->get_int("ltcg_112_indexed_rate_bps");
    p.vda_bps = cg->get_int("vda_115bbh_rate_bps");
    p.buyback_as_cg = cg->get_bool("buyback_as_capital_gains", false);
    p.cii_sell = cg->get_int("cii_fy2526");
    if (!cg->get_money("ltcg_112a_exemption", p.ltcg_112a_exempt, err, true) ||
        !cg->get_money("sec_54_54f_cap", p.cap_54_54f, err, true) ||
        !cg->get_money("sec_54ec_cap", p.cap_54ec, err, true)) return false;
    for (const auto& kv : cii->oval) {
        p.cii[std::stoll(kv.first)] = kv.second.ival;
    }

    if (!os->get_money("family_pension_cap_new", p.fp_cap_new, err, true) ||
        !os->get_money("family_pension_cap_old", p.fp_cap_old, err, true) ||
        !os->get_money("gift_threshold_56_2_x", p.gift_thr, err, true) ||
        !os->get_money("agri_partial_integration_threshold", p.agri_thr, err, true)) return false;
    p.fp_num = os->get_int("family_pension_fraction_num", 1);
    p.fp_den = os->get_int("family_pension_fraction_den", 3);
    p.win_115bb_bps = os->get_int("winnings_115bb_rate_bps");
    p.win_115bbj_bps = os->get_int("online_games_115bbj_rate_bps");

    if (!ded->get_money("cap_80c_combined", p.cap_80c, err, true) ||
        !ded->get_money("cap_80ccd_1b", p.cap_80ccd1b, err, true) ||
        !ded->get_money("cap_80d_self_base", p.cap_80d_sb, err, true) ||
        !ded->get_money("cap_80d_self_senior", p.cap_80d_ss, err, true) ||
        !ded->get_money("cap_80d_parents_base", p.cap_80d_pb, err, true) ||
        !ded->get_money("cap_80d_parents_senior", p.cap_80d_ps, err, true) ||
        !ded->get_money("cap_80d_preventive", p.cap_80d_prev, err, true) ||
        !ded->get_money("cap_80eeb", p.cap_80eeb, err, true) ||
        !ded->get_money("cap_80tta", p.cap_80tta, err, true) ||
        !ded->get_money("cap_80ttb", p.cap_80ttb, err, true) ||
        !ded->get_money("cap_80u_normal", p.cap_80u_norm, err, true) ||
        !ded->get_money("cap_80u_severe", p.cap_80u_sev, err, true) ||
        !ded->get_money("cap_80ddb_normal", p.cap_80ddb_norm, err, true) ||
        !ded->get_money("cap_80ddb_senior", p.cap_80ddb_sen, err, true) ||
        !ded->get_money("cap_80gg_monthly", p.cap_80gg_mo, err, true) ||
        !ded->get_money("cash_80g_limit", p.cash_80g_lim, err, true)) return false;
    p.rate_80ccd2_new_bps = ded->get_int("rate_80ccd_2_new_all_bps");
    p.rate_80ccd2_old_govt_bps = ded->get_int("rate_80ccd_2_old_govt_bps");
    p.rate_80ccd2_old_priv_bps = ded->get_int("rate_80ccd_2_old_private_bps");

    if (!load_slabs(sl->get("new"), p.slabs_new, err) ||
        !load_slabs(sl->get("old_below_60"), p.slabs_old_b60, err) ||
        !load_slabs(sl->get("old_senior"), p.slabs_old_sen, err) ||
        !load_slabs(sl->get("old_super_senior"), p.slabs_old_sup, err)) return false;
    if (!sl->get_money("rebate_87a_new_limit", p.reb_new_lim, err, true) ||
        !sl->get_money("rebate_87a_new_max", p.reb_new_max, err, true) ||
        !sl->get_money("rebate_87a_old_limit", p.reb_old_lim, err, true) ||
        !sl->get_money("rebate_87a_old_max", p.reb_old_max, err, true)) return false;
    p.cess_bps = sl->get_int("cess_rate_bps");
    p.sc_cap_special_bps = sl->get_int("surcharge_cap_special_bps");
    const JsonVal* bands = sl->get("surcharge_thresholds");
    if (!bands || !bands->is_arr()) { err = "Missing surcharge_thresholds"; return false; }
    for (const auto& b : bands->aval) {
        SurchargeBand sb;
        if (!b.get_money("above", sb.above, err, true)) return false;
        sb.rate_new_bps = b.get_int("rate_new_bps");
        sb.rate_old_bps = b.get_int("rate_old_bps");
        p.sc_bands.push_back(sb);
    }

    if (!cmp->get_money("sec_234b_min_tax", p.c234b_min_tax, err, true) ||
        !cmp->get_money("sec_234f_fee_high", p.c234f_high, err, true) ||
        !cmp->get_money("sec_234f_fee_low", p.c234f_low, err, true) ||
        !cmp->get_money("sec_234f_threshold", p.c234f_thr, err, true)) return false;
    p.c234b_thr_bps = cmp->get_int("sec_234b_threshold_bps");
    p.c234_rate_bps = cmp->get_int("sec_234_interest_rate_bps");
    p.c244a_rate_bps = cmp->get_int("sec_244a_interest_rate_bps");
    p.c244a_min_ref_bps = cmp->get_int("sec_244a_min_refund_bps");
    p.q1_tgt_bps = cmp->get_int("sec_234c_q1_target_bps");
    p.q1_safe_bps = cmp->get_int("sec_234c_q1_safe_bps");
    p.q2_tgt_bps = cmp->get_int("sec_234c_q2_target_bps");
    p.q2_safe_bps = cmp->get_int("sec_234c_q2_safe_bps");
    p.q3_tgt_bps = cmp->get_int("sec_234c_q3_target_bps");
    p.q4_tgt_bps = cmp->get_int("sec_234c_q4_target_bps");
    return true;
}

// ---------- Calendar & Age Helpers (Preceding-day rule on 2026-03-31) ----------
static bool parse_ymd(std::string_view s, int& y, int& m, int& d) {
    if (s.size() != 10 || s[4] != '-' || s[7] != '-') return false;
    auto dig = [&](size_t idx, size_t len) -> int {
        int val = 0;
        for (size_t i = 0; i < len; i++) {
            char c = s[idx + i];
            if (c < '0' || c > '9') return -1;
            val = val * 10 + (c - '0');
        }
        return val;
    };
    y = dig(0, 4); m = dig(5, 2); d = dig(8, 2);
    return y >= 1900 && y <= 2100 && m >= 1 && m <= 12 && d >= 1 && d <= 31;
}

static std::string derive_age_cat(const std::string& dob, int64_t ref_year) {
    int y = 0, m = 0, d = 0;
    if (!parse_ymd(dob, y, m, d)) return "BELOW_60";
    // Preceding-day rule: reference date = <ref_year>-04-01 (day after FY end <ref_year>-03-31)
    int age = static_cast<int>(ref_year) - y;
    if (m > 4 || (m == 4 && d > 1)) age--;
    if (age >= 80) return "SUPER_SENIOR";
    if (age >= 60) return "SENIOR";
    return "BELOW_60";
}

// Months (or part thereof) late between two YYYY-MM-DD dates (0 if d2 <= d1).
static int64_t months_delay(const std::string& from_s, const std::string& to_s) {
    int y1 = 0, m1 = 0, d1 = 0, y2 = 0, m2 = 0, d2 = 0;
    if (!parse_ymd(from_s, y1, m1, d1) || !parse_ymd(to_s, y2, m2, d2)) return 0;
    if (y2 < y1 || (y2 == y1 && (m2 < m1 || (m2 == m1 && d2 <= d1)))) return 0;
    int64_t diff_months = (y2 - y1) * 12 + (m2 - m1);
    if (d2 > d1) diff_months += 1;
    return max128(1, diff_months);
}

static const std::vector<Slab>& pick_slabs(const Params& p, bool is_new, const std::string& age_cat, bool is_resident) {
    if (is_new) return p.slabs_new;
    if (is_resident && age_cat == "SUPER_SENIOR") return p.slabs_old_sup;
    if (is_resident && age_cat == "SENIOR") return p.slabs_old_sen;
    return p.slabs_old_b60;
}

static i128 basic_exemption_limit(const std::vector<Slab>& slabs) {
    if (!slabs.empty() && slabs[0].rate_bps == 0 && !slabs[0].unbounded) return slabs[0].up_to;
    return 0;
}

static i128 compute_slab_tax(i128 income, const std::vector<Slab>& slabs) {
    if (income <= 0) return 0;
    i128 prev = 0;
    i128 tax = 0;
    for (const auto& sl : slabs) {
        if (income <= prev) break;
        i128 top = sl.unbounded ? income : min128(income, sl.up_to);
        i128 slice = top - prev;
        if (slice > 0 && sl.rate_bps > 0) {
            // Exact rupee slab tax with ROUND_HALF_UP matching statutory slab tables.
            tax += mul_bps(slice, sl.rate_bps, true);
        }
        if (sl.unbounded) break;
        prev = sl.up_to;
    }
    return tax;
}

// Compute bracket rate for surcharge (without special cap) given total income T.
static int64_t surcharge_bracket_rate(i128 ti, const Params& p, bool is_new) {
    int64_t rate = 0;
    for (const auto& b : p.sc_bands) {
        if (ti > b.above) rate = is_new ? b.rate_new_bps : b.rate_old_bps;
    }
    return rate;
}

// Helper: compute surcharge given (capped_tax, uncapped_tax, capped_inc, uncapped_inc).
// Implements Finance Act 2019/2020 proviso: 15% cap on 111A/112A/112/dividends, AND
// 15% cap on other income if other_income <= Rs 2 Cr!
static i128 raw_surcharge_exact(
    i128 capped_tax,
    i128 uncapped_tax,
    i128 capped_inc,
    i128 uncapped_inc,
    const Params& p,
    bool is_new
) {
    i128 total_inc = capped_inc + uncapped_inc;
    if (total_inc <= 5000000 * PAISE) return 0;
    int64_t full_rate = surcharge_bracket_rate(total_inc, p, is_new);
    int64_t capped_rate = min128(full_rate, p.sc_cap_special_bps);
    int64_t uncapped_rate = full_rate;
    if (uncapped_inc <= 20000000 * PAISE && uncapped_rate > p.sc_cap_special_bps) {
        uncapped_rate = p.sc_cap_special_bps;
    } else if (uncapped_inc > 20000000 * PAISE && uncapped_inc <= 50000000 * PAISE && uncapped_rate > 2500) {
        uncapped_rate = 2500;
    }
    i128 sc_cap = mul_bps(capped_tax, capped_rate, true);
    i128 sc_unc = mul_bps(uncapped_tax, uncapped_rate, true);
    return sc_cap + sc_unc;
}

// ---------- Full Return Computation Output ----------
struct WorkingStep {
    std::string section_1961;
    std::string section_2025;
    std::string label;
    i128 amount = 0;
};

struct RegimeResult {
    std::string regime;
    // Heads
    i128 gross_salary = 0;
    i128 perquisites = 0;
    i128 hra_exempt = 0;
    i128 std_deduction = 0;
    i128 prof_tax = 0;
    i128 salary_net = 0;
    i128 hp_net_raw = 0;
    i128 hp_taxable = 0;
    i128 hp_cf_out = 0;
    i128 biz_44ad = 0;
    i128 biz_44ada = 0;
    i128 biz_regular = 0;
    i128 biz_speculative = 0;
    bool has_biz_reg_input = false;
    i128 biz_taxable = 0;
    i128 biz_spec_taxable = 0;
    i128 biz_cf_out = 0;
    i128 spec_cf_out = 0;
    // Capital gains (post-setoff)
    i128 cg_stcg_normal = 0;
    i128 cg_stcg_111a = 0;
    i128 cg_ltcg_112a_raw = 0;
    i128 cg_ltcg_112a_taxable = 0;
    i128 cg_ltcg_112_no_idx = 0;
    i128 cg_ltcg_112_idx_gain = 0;
    i128 cg_prop_choice_no_idx_tax = 0;
    i128 cg_prop_choice_idx_tax = 0;
    std::string cg_prop_best_mode = "NOT_APPLICABLE";
    i128 cg_prop_savings = 0;
    i128 cg_vda_115bbh = 0;
    i128 cg_stcl_cf_out = 0;
    i128 cg_ltcl_cf_out = 0;
    // Other sources
    i128 os_normal = 0;
    i128 dividends = 0;
    i128 family_pension_ded = 0;
    i128 os_winnings_115bb = 0;
    i128 os_online_games_115bbj = 0;
    // Totals & deductions
    i128 gti_normal = 0;
    i128 gti_total = 0;
    i128 ded_80c = 0, ded_80ccd1b = 0, ded_80ccd2 = 0, ded_80d = 0, ded_80e = 0, ded_80eeb = 0;
    i128 ded_80g = 0, ded_80gg = 0, ded_80tta_ttb = 0, ded_80u_dd = 0, ded_80ddb = 0;
    i128 chapter_via_total = 0;
    i128 ti_before_round = 0;
    i128 ti_rounded = 0;
    i128 ti_normal = 0;
    i128 basic_exemp_shifted = 0;
    // Tax & adjustments
    i128 slab_tax = 0;
    i128 tax_111a = 0;
    i128 tax_112a = 0;
    i128 tax_112 = 0;
    i128 tax_vda = 0;
    i128 tax_115bb = 0;
    i128 tax_115bbj = 0;
    i128 special_rate_tax = 0;
    i128 rebate_87a = 0;
    i128 marginal_relief_87a = 0;
    i128 tax_after_rebate = 0;
    i128 surcharge_before_relief = 0;
    i128 marginal_relief_surcharge = 0;
    i128 surcharge = 0;
    int64_t surcharge_bracket_bps = 0;
    i128 cess = 0;
    i128 total_tax_before_round = 0;
    i128 total_tax = 0;
    i128 relief_89_1 = 0;
    i128 ftc_form67 = 0;
    i128 buyback_as_dividend = 0;
    i128 buyback_as_cg_gain = 0;
    // Compliance (234A/B/C/F/244A)
    i128 interest_234a = 0;
    i128 interest_234b = 0;
    i128 interest_234c = 0;
    i128 fee_234f = 0;
    i128 refund_interest_244a = 0;
    i128 total_payable_with_interest = 0;
    i128 taxes_paid = 0;
    i128 net_tax_payable = 0;
    i128 refund_due = 0;
    int64_t effective_rate_bps = 0;
    bool agri_integrated = false;
    bool bfla_blocked_belated = false;
    bool audit_44ab_required = false;
    bool form_10iea_required = false;
    std::string filing_date;
    std::string due_date;
    bool is_belated = false;
    std::string filing_window_status = "TIMELY";
    std::vector<WorkingStep> workings;
};

struct EngineOutput {
    bool ok = false;
    std::string error_code;
    std::string error_msg;
    std::string residency;
    std::string age_cat;
    std::string filing_type;
    std::string filing_date;
    std::string due_date;
    bool is_belated = false;
    std::string filing_window_status = "TIMELY";
    std::string itr_form;
    std::vector<std::string> itr_reasons;
    std::string cheaper_regime;
    i128 savings_rupees = 0;
    bool recommendation_suppressed = false;
    std::string suppression_reason;
    bool has_new = false, has_old = false;
    RegimeResult r_new, r_old;
    std::vector<std::string> warnings;
    std::vector<std::string> open_questions;
    std::vector<std::string> ca_escalation_reasons;
    int64_t compute_us = 0;
};

static bool compute_one_regime(
    const JsonVal& req,
    const Params& p,
    bool is_new,
    const std::string& age_cat,
    const std::string& residency,
    const std::string& filing_type,
    RegimeResult& res,
    std::vector<std::string>& warnings,
    std::vector<std::string>& oqs,
    std::string& err
) {
    res = RegimeResult{};
    res.regime = is_new ? "NEW" : "OLD";
    auto add_w = [&](const char* s1961, const char* s2025, const std::string& lbl, i128 amt) {
        res.workings.push_back({s1961, s2025, lbl, amt});
    };

    const bool is_resident = (residency == "ROR" || residency == "RNOR");
    const auto& slabs = pick_slabs(p, is_new, age_cat, is_resident);
    const i128 basic_exemp = basic_exemption_limit(slabs);

    // 1. SALARY (s.15-17)
    i128 total_gross = 0, total_perq = 0, total_basic = 0, total_hra_received = 0, total_hra_ex = 0, total_pt = 0, total_emp_nps = 0;
    bool is_govt_emp = false;
    if (const JsonVal* emps = req.get("employers"); emps && emps->is_arr()) {
        for (const auto& emp : emps->aval) {
            i128 g = 0, pq = 0, bas = 0, hra = 0, rent = 0, pt = 0, nps2 = 0;
            if (!emp.get_money("gross_salary", g, err) ||
                !emp.get_money("perquisites", pq, err) ||
                !emp.get_money("basic_plus_da", bas, err) ||
                !emp.get_money("hra_received", hra, err) ||
                !emp.get_money("rent_paid", rent, err) ||
                !emp.get_money("professional_tax", pt, err) ||
                !emp.get_money("employer_nps_80ccd2", nps2, err)) return false;
            total_gross += max128(0, g);
            total_perq += max128(0, pq);
            total_basic += max128(0, bas);
            total_hra_received += max128(0, hra);
            total_pt += max128(0, pt);
            total_emp_nps += max128(0, nps2);
            std::string et = emp.get_str("employer_type", "PRIVATE");
            if (et == "CENTRAL_GOVT" || et == "STATE_GOVT") is_govt_emp = true;
            if (!is_new && hra > 0 && rent > 0 && bas > 0) {
                bool metro = emp.get_bool("metro_city", false);
                std::string city_raw = emp.get_str("city", "");
                if (!city_raw.empty()) {
                    std::string cu;
                    cu.reserve(city_raw.size());
                    for (unsigned char ch : city_raw) {
                        cu.push_back((ch >= 'a' && ch <= 'z') ? static_cast<char>(ch - 'a' + 'A') : static_cast<char>(ch));
                    }
                    if (cu == "BANGALORE") cu = "BENGALURU";
                    else if (cu == "BOMBAY") cu = "MUMBAI";
                    else if (cu == "CALCUTTA") cu = "KOLKATA";
                    else if (cu == "MADRAS") cu = "CHENNAI";
                    metro = (std::find(p.hra_metro_cities.begin(), p.hra_metro_cities.end(), cu) != p.hra_metro_cities.end());
                }
                i128 r1 = hra;
                i128 r2 = clamp0(rent - mul_bps(bas, p.hra_rent_floor_bps, false));
                i128 r3 = mul_bps(bas, metro ? p.hra_metro_bps : p.hra_non_metro_bps, false);
                i128 ex = min128(r1, min128(r2, r3));
                total_hra_ex += ex;
            }
        }
    }
    i128 gross_plus_perq = total_gross + total_perq;
    i128 gross_after_ex = clamp0(gross_plus_perq - total_hra_ex);
    i128 std_ded = gross_after_ex > 0 ? min128(gross_after_ex, is_new ? p.std_ded_new : p.std_ded_old) : 0;
    i128 pt_ded = (!is_new && gross_after_ex > std_ded) ? min128(min128(total_pt, p.pt_cap_old), gross_after_ex - std_ded) : 0;
    res.gross_salary = total_gross;
    res.perquisites = total_perq;
    res.hra_exempt = total_hra_ex;
    res.std_deduction = std_ded;
    res.prof_tax = pt_ded;
    res.salary_net = clamp0(gross_after_ex - std_ded - pt_ded);
    if (gross_plus_perq > 0) {
        add_w("s.15-17", "s.15-19", "Gross salary + taxable perquisites", gross_plus_perq);
        if (total_hra_ex > 0) add_w("s.10(13A)", "Sch.II", "HRA exemption (Rule 2A)", -total_hra_ex);
        add_w("s.16(ia)", "s.19", "Standard deduction", -std_ded);
        if (pt_ded > 0) add_w("s.16(iii)", "s.19", "Professional tax deduction", -pt_ded);
        add_w("s.15", "s.15", "Net taxable salary", res.salary_net);
    }

    // 2. HOUSE PROPERTY (s.22-24, up to 2 SOP)
    i128 sop_int_acq_used = 0, sop_int_rep_used = 0;
    i128 hp_lop_sum = 0, hp_sop_loss = 0;
    if (const JsonVal* hps = req.get("house_properties"); hps && hps->is_arr()) {
        int sop_count = 0;
        for (const auto& hp : hps->aval) {
            std::string htype = hp.get_str("type", "SELF_OCCUPIED");
            i128 rent = 0, mt = 0, intr = 0, pre_int = 0, share_bps = 10000;
            if (!hp.get_money("annual_rent", rent, err) ||
                !hp.get_money("municipal_taxes", mt, err) ||
                !hp.get_money("interest_paid", intr, err) ||
                !hp.get_money("pre_construction_interest_one_fifth", pre_int, err)) return false;
            int64_t sh = hp.get_int("ownership_pct", 100);
            if (sh < 0) sh = 0;
            if (sh > 100) sh = 100;
            share_bps = sh * 100;
            i128 tot_int = mul_bps(max128(0, intr) + max128(0, pre_int), static_cast<int64_t>(share_bps), true);
            if (htype == "SELF_OCCUPIED") {
                sop_count++;
                if (sop_count > 2) {
                    warnings.push_back("More than 2 self-occupied properties: excess treated as deemed let-out in filing.");
                }
                if (!is_new) {
                    bool is_repair = hp.get_bool("repair_only_loan", false);
                    if (is_repair) {
                        i128 allow = min128(tot_int, clamp0(p.hp_sop_basic - sop_int_rep_used));
                        sop_int_rep_used += allow;
                        // Combined SOP cap is Rs 2,00,000 overall across 2 SOPs
                        i128 rem_comb = clamp0(p.hp_sop_enh - sop_int_acq_used);
                        allow = min128(allow, rem_comb);
                        sop_int_acq_used += allow;
                        hp_sop_loss -= allow;
                    } else {
                        i128 allow = min128(tot_int, clamp0(p.hp_sop_enh - sop_int_acq_used));
                        sop_int_acq_used += allow;
                        hp_sop_loss -= allow;
                    }
                }
            } else {
                i128 nav = clamp0(mul_bps(max128(0, rent) - max128(0, mt), static_cast<int64_t>(share_bps), true));
                i128 sd = mul_bps(nav, p.hp_std_ded_bps, false);
                hp_lop_sum += (nav - sd - tot_int);
            }
        }
    }
    res.hp_net_raw = hp_lop_sum + hp_sop_loss;
    if (res.hp_net_raw != 0) {
        add_w("s.22-24", "s.20-22", "House property net (pre inter-head cap)", res.hp_net_raw);
    }

    // 3. BUSINESS / PROFESSION / PRESUMPTIVE (s.44AD / 44ADA / F&O / Speculative)
    i128 b_44ad = 0, b_44ada = 0, b_reg = 0, b_spec = 0;
    bool has_biz = false;
    if (const JsonVal* biz = req.get("business"); biz && biz->is_obj()) {
        i128 ad_dig = 0, ad_cash = 0, ad_decl = 0, ada_gr = 0, ada_cash = 0, ada_decl = 0;
        i128 reg_prof = 0, reg_turn = 0, reg_dig = 0, fno_profit = 0, fno_turn = 0, spec_prof = 0;
        if (!biz->get_money("ad_digital_turnover", ad_dig, err) ||
            !biz->get_money("ad_cash_turnover", ad_cash, err) ||
            !biz->get_money("ad_declared_profit", ad_decl, err) ||
            !biz->get_money("ada_gross_receipts", ada_gr, err) ||
            !biz->get_money("ada_cash_receipts", ada_cash, err) ||
            !biz->get_money("ada_declared_profit", ada_decl, err) ||
            !biz->get_money("regular_net_profit", reg_prof, err) ||
            !biz->get_money("regular_turnover", reg_turn, err) ||
            !biz->get_money("regular_digital_receipts", reg_dig, err) ||
            !biz->get_money("fno_net_profit", fno_profit, err) ||
            !biz->get_money("fno_turnover", fno_turn, err) ||
            !biz->get_money("speculative_net_profit", spec_prof, err)) return false;

        i128 ad_tot = max128(0, ad_dig) + max128(0, ad_cash);
        if (ad_tot > 0) {
            has_biz = true;
            bool cash_ok = (ad_cash * 10000 <= ad_tot * p.b44ad_cash_thr_bps);
            i128 ad_limit = cash_ok ? p.b44ad_dig : p.b44ad_std;
            if (ad_tot > ad_limit) {
                res.audit_44ab_required = true;
                warnings.push_back("44AD turnover exceeds eligible ceiling (" + fmt_money(ad_limit) + "): regular books / s.44AB audit required.");
            }
            i128 min_ad = mul_bps(ad_dig, p.b44ad_dig_bps, true) + mul_bps(ad_cash, p.b44ad_cash_bps, true);
            b_44ad = max128(min_ad, ad_decl);
        }

        if (ada_gr > 0) {
            has_biz = true;
            bool cash_ok = (ada_cash * 10000 <= ada_gr * p.b44ada_cash_thr_bps);
            i128 ada_limit = cash_ok ? p.b44ada_dig : p.b44ada_std;
            if (ada_gr > ada_limit) {
                res.audit_44ab_required = true;
                warnings.push_back("44ADA gross receipts exceed eligible ceiling (" + fmt_money(ada_limit) + "): regular books / s.44AB audit required.");
            }
            i128 min_ada = mul_bps(ada_gr, p.b44ada_bps, true);
            b_44ada = max128(min_ada, ada_decl);
        }

        b_reg = reg_prof + fno_profit;
        if (reg_turn > 0 || fno_turn > 0 || reg_prof != 0 || fno_profit != 0 || b_reg != 0) {
            has_biz = true;
            res.has_biz_reg_input = true;
            i128 tot_turn = max128(0, reg_turn) + max128(0, fno_turn);
            bool digital_95 = (tot_turn > 0 && (max128(0, reg_dig) + max128(0, fno_turn)) * 10000 >= tot_turn * 9500);
            i128 audit_lim = digital_95 ? p.b44ab_dig : p.b44ab_std;
            if (tot_turn > audit_lim) {
                res.audit_44ab_required = true;
                warnings.push_back("Business/F&O turnover exceeds s.44AB audit threshold (" + fmt_money(audit_lim) + "): CA audit report Form 3CB-3CD required.");
            }
        }
        b_spec = spec_prof;
        if (b_spec != 0) {
            has_biz = true;
            res.has_biz_reg_input = true;
        }
        if (has_biz && !is_new) {
            res.form_10iea_required = true;
        }
    }
    res.biz_44ad = b_44ad;
    res.biz_44ada = b_44ada;
    res.biz_regular = b_reg;
    res.biz_speculative = b_spec;
    i128 biz_non_spec_raw = b_44ad + b_44ada + b_reg;
    if (biz_non_spec_raw != 0) add_w("s.28/44AD/44ADA", "s.26/58", "Business & profession net (incl. F&O)", biz_non_spec_raw);
    if (b_spec != 0) add_w("s.43(5)", "s.26", "Speculative business (intraday) net", b_spec);

    // 4. CAPITAL GAINS (post-Finance Act 2024/2025 rates + pre-Jul-2024 property CII comparison)
    i128 stcg_norm = 0, stcg_111a = 0, ltcg_112a = 0, ltcg_112_no_idx = 0, ltcg_112_idx_gain = 0;
    i128 vda_gain = 0, stcl_cy = 0, ltcl_cy = 0;
    i128 ex_54_used = 0, ex_54ec_used = 0, ex_54f_used = 0;
    if (const JsonVal* cg = req.get("capital_gains"); cg && cg->is_obj()) {
        i128 sn = 0, s111 = 0, l112a = 0, l112 = 0, vda_proceeds = 0, vda_cost = 0, ex54 = 0, ex54ec = 0, ex54f = 0;
        i128 bb_proc = 0, bb_cost = 0;
        bool bb_is_ltcg = false;
        if (!cg->get_money("stcg_normal", sn, err) ||
            !cg->get_money("stcg_111a", s111, err) ||
            !cg->get_money("ltcg_112a", l112a, err) ||
            !cg->get_money("ltcg_112_no_index", l112, err) ||
            !cg->get_money("vda_proceeds", vda_proceeds, err) ||
            !cg->get_money("vda_cost", vda_cost, err) ||
            !cg->get_money("buyback_proceeds", bb_proc, err) ||
            !cg->get_money("buyback_cost", bb_cost, err) ||
            !cg->get_money("exemption_54", ex54, err) ||
            !cg->get_money("exemption_54ec", ex54ec, err) ||
            !cg->get_money("exemption_54f", ex54f, err)) return false;
        bb_is_ltcg = cg->get_bool("buyback_is_ltcg", false);
        // Retail share buyback regime switch: FY25-26 (ITA 1961) = dividend income; TY26-27 (ITA 2025, Budget 2026) = Capital Gains!
        if (bb_proc > 0) {
            if (p.buyback_as_cg) {
                i128 bb_gain = bb_proc - max128(0, bb_cost);
                res.buyback_as_cg_gain = bb_gain;
                if (bb_is_ltcg) {
                    if (bb_gain < 0) ltcl_cy += -bb_gain; else ltcg_112a += bb_gain;
                } else {
                    if (bb_gain < 0) stcl_cy += -bb_gain; else stcg_111a += bb_gain;
                }
            } else {
                // FY25-26: gross buyback proceeds taxed as dividend (cost becomes capital loss for equity)
                res.buyback_as_dividend = bb_proc;
                if (bb_cost > 0) ltcl_cy += bb_cost;
                warnings.push_back("FY 2025-26 share buyback treated as deemed dividend u/s 2(22)(f); cost logged as capital loss (shifted back to CG in TY 2026-27 per Budget 2026).");
            }
        }

        // Track CY negative gains into loss buckets cleanly
        if (sn < 0) stcl_cy += -sn; else stcg_norm += sn;
        if (s111 < 0) stcl_cy += -s111; else stcg_111a += s111;
        if (l112a < 0) ltcl_cy += -l112a; else ltcg_112a += l112a;
        if (l112 < 0) ltcl_cy += -l112; else ltcg_112_no_idx += l112;

        // Rollover exemptions (54/54F capped at Rs 10Cr, 54EC at Rs 50L)
        ex_54_used = min128(max128(0, ex54), p.cap_54_54f);
        ex_54ec_used = min128(max128(0, ex54ec), p.cap_54ec);
        ex_54f_used = min128(max128(0, ex54f), p.cap_54_54f);

        // Pre-23-July-2024 Property Grandfathering Comparator (Resident Individual/HUF only)
        if (const JsonVal* props = cg->get("pre_2024_properties"); props && props->is_arr()) {
            i128 tot_no_idx_tax = 0, tot_idx_tax = 0;
            bool any_prop = false;
            for (const auto& pr : props->aval) {
                i128 sale = 0, cost = 0, pex = 0;
                if (!pr.get_money("sale_price", sale, err) ||
                    !pr.get_money("cost_actual", cost, err) ||
                    !pr.get_money("exemption_54_54ec", pex, err)) return false;
                if (sale <= 0 && cost <= 0) continue;
                any_prop = true;
                int64_t buy_yr = pr.get_int("purchase_fy_start", 2015);
                auto it = p.cii.find(buy_yr);
                int64_t cii_buy = (it != p.cii.end() && it->second > 0) ? it->second : 100;
                i128 cost_indexed = mul_frac_down(cost, p.cii_sell, cii_buy);
                i128 g_no_idx = sale - cost - max128(0, pex);
                i128 g_idx = sale - cost_indexed - max128(0, pex);
                i128 t_no_idx = g_no_idx > 0 ? mul_bps(g_no_idx, p.ltcg_112_no_idx_bps, true) : 0;
                i128 t_idx = g_idx > 0 ? mul_bps(g_idx, p.ltcg_112_idx_bps, true) : 0;
                tot_no_idx_tax += t_no_idx;
                tot_idx_tax += t_idx;
                if (is_resident && t_idx < t_no_idx) {
                    // Grandfathered 20% indexed option saves tax (capped at zero, never extra loss).
                    ltcg_112_idx_gain += clamp0(g_idx);
                    res.cg_prop_best_mode = "INDEXED_20_PERCENT";
                } else {
                    if (g_no_idx < 0) ltcl_cy += -g_no_idx;
                    else ltcg_112_no_idx += g_no_idx;
                    if (res.cg_prop_best_mode == "NOT_APPLICABLE") {
                        res.cg_prop_best_mode = "NO_INDEX_12_5_PERCENT";
                    }
                }
            }
            if (any_prop) {
                res.cg_prop_choice_no_idx_tax = tot_no_idx_tax;
                res.cg_prop_choice_idx_tax = tot_idx_tax;
                res.cg_prop_savings = is_resident ? abs128(tot_no_idx_tax - tot_idx_tax) : 0;
            }
        }

        // Apply residual 54 / 54EC / 54F exemptions to LTCG 112 (no-index) then 112A (above 1.25L)
        i128 rem_ex = ex_54_used + ex_54ec_used + ex_54f_used;
        if (rem_ex > 0 && ltcg_112_no_idx > 0) {
            i128 used = min128(rem_ex, ltcg_112_no_idx);
            ltcg_112_no_idx -= used;
            rem_ex -= used;
        }
        if (rem_ex > 0 && ltcg_112_idx_gain > 0) {
            i128 used = min128(rem_ex, ltcg_112_idx_gain);
            ltcg_112_idx_gain -= used;
            rem_ex -= used;
        }
        if (rem_ex > 0 && ltcg_112a > 0) {
            i128 used = min128(rem_ex, ltcg_112a);
            ltcg_112a -= used;
        }

        // VDA / Crypto u/s 115BBH: zero expense except cost, zero loss set-off, zero CF
        if (vda_proceeds > 0 || vda_cost > 0) {
            vda_gain = clamp0(vda_proceeds - max128(0, vda_cost));
            if (vda_proceeds < vda_cost) {
                warnings.push_back("VDA/Crypto net loss ignored: s.115BBH forbids setting off or carrying forward VDA losses.");
            }
        }
    }

    // 5. OTHER SOURCES + AGRICULTURAL INCOME
    i128 os_sav = 0, os_fd = 0, os_ref = 0, os_div = 0, os_fp = 0, os_gifts = 0;
    i128 os_win_115bb = 0, os_win_115bbj = 0, agri_inc = 0;
    if (const JsonVal* os = req.get("other_sources"); os && os->is_obj()) {
        if (!os->get_money("interest_savings", os_sav, err) ||
            !os->get_money("interest_deposits", os_fd, err) ||
            !os->get_money("interest_refund", os_ref, err) ||
            !os->get_money("dividends", os_div, err) ||
            !os->get_money("family_pension", os_fp, err) ||
            !os->get_money("gifts_non_relative", os_gifts, err) ||
            !os->get_money("winnings_115bb", os_win_115bb, err) ||
            !os->get_money("online_games_115bbj", os_win_115bbj, err) ||
            !os->get_money("agricultural_income", agri_inc, err)) return false;
    }
    os_sav = max128(0, os_sav);
    os_fd = max128(0, os_fd);
    os_ref = max128(0, os_ref);
    os_div = max128(0, os_div);
    os_fp = max128(0, os_fp);
    os_win_115bb = max128(0, os_win_115bb);
    os_win_115bbj = max128(0, os_win_115bbj);
    agri_inc = max128(0, agri_inc);

    i128 fp_ded = 0;
    if (os_fp > 0) {
        i128 cap = is_new ? p.fp_cap_new : p.fp_cap_old;
        fp_ded = min128(cap, mul_frac_down(os_fp, p.fp_num, p.fp_den));
    }
    i128 taxable_gift = (os_gifts > p.gift_thr) ? os_gifts : 0;
    os_div += res.buyback_as_dividend;
    i128 os_normal = os_sav + os_fd + os_ref + os_div + clamp0(os_fp - fp_ded) + taxable_gift;
    res.dividends = os_div;
    res.family_pension_ded = fp_ded;
    res.os_normal = os_normal;
    res.os_winnings_115bb = os_win_115bb;
    res.os_online_games_115bbj = os_win_115bbj;
    if (os_normal > 0) add_w("s.56/57", "s.92/93", "Other sources normal-rate (incl. dividends & net family pension)", os_normal);

    // 6. INTRA-HEAD & INTER-HEAD SET-OFF + BROUGHT-FORWARD LOSSES (BFLA, s.70-74, s.80)
    i128 bf_hp = 0, bf_biz = 0, bf_spec = 0, bf_stcl = 0, bf_ltcl = 0;
    bool bf_on_time = true;
    if (const JsonVal* bf = req.get("brought_forward_losses"); bf && bf->is_obj()) {
        if (!bf->get_money("hp_loss", bf_hp, err) ||
            !bf->get_money("business_loss", bf_biz, err) ||
            !bf->get_money("speculative_loss", bf_spec, err) ||
            !bf->get_money("stcl", bf_stcl, err) ||
            !bf->get_money("ltcl", bf_ltcl, err)) return false;
        bf_on_time = bf->get_bool("filed_within_due_date", true);
    }
    if (!bf_on_time && (bf_biz > 0 || bf_spec > 0 || bf_stcl > 0 || bf_ltcl > 0)) {
        res.bfla_blocked_belated = true;
        bf_biz = 0; bf_spec = 0; bf_stcl = 0; bf_ltcl = 0;
        warnings.push_back("s.80 guard: brought-forward business/speculative/capital losses disallowed because prior return was filed belatedly. HP loss remains allowed.");
    }

    // Current-year HP loss inter-head cap
    i128 h_sal = res.salary_net;
    i128 h_biz = clamp0(biz_non_spec_raw);
    i128 biz_loss_cy = biz_non_spec_raw < 0 ? -biz_non_spec_raw : 0;
    i128 h_spec = clamp0(b_spec);
    i128 spec_loss_cy = b_spec < 0 ? -b_spec : 0;
    i128 h_os = os_normal;
    i128 h_hp_pos = clamp0(res.hp_net_raw);
    i128 hp_loss_cy = res.hp_net_raw < 0 ? -res.hp_net_raw : 0;

    // 6a. Speculative intra-head
    if (spec_loss_cy > 0 && h_spec > 0) {
        i128 u = min128(spec_loss_cy, h_spec);
        h_spec -= u; spec_loss_cy -= u;
    }

    // 6b. Capital gains intra-head (STCL absorbs highest rate first: normal -> 111A -> 112 indexed -> 112 -> 112A excess over 1.25L -> 112A rest)
    auto absorb = [](i128& loss, i128& gain) {
        i128 u = min128(loss, gain);
        loss -= u;
        gain -= u;
    };
    absorb(stcl_cy, stcg_norm);
    absorb(stcl_cy, stcg_111a);
    absorb(stcl_cy, ltcg_112_idx_gain);
    absorb(stcl_cy, ltcg_112_no_idx);
    // Preserve 1.25L tax-free LTCG 112A until needed so losses aren't wasted!
    i128 ltcg_112a_excess = clamp0(ltcg_112a - p.ltcg_112a_exempt);
    i128 ltcg_112a_base = min128(ltcg_112a, p.ltcg_112a_exempt);
    absorb(stcl_cy, ltcg_112a_excess);
    // LTCL absorbs LTCG only (highest rate first, saving 1.25L exemption!)
    absorb(ltcl_cy, ltcg_112_idx_gain);
    absorb(ltcl_cy, ltcg_112_no_idx);
    absorb(ltcl_cy, ltcg_112a_excess);
    ltcg_112a = ltcg_112a_base + ltcg_112a_excess;

    // 6c. Inter-head: HP loss (capped at Rs 2L in OLD, Rs 0 in NEW u/s 115BAC!)
    i128 hp_inter_cap = is_new ? p.hp_inter_cap_new : p.hp_inter_cap_old;
    i128 hp_inter_avail = min128(hp_loss_cy, hp_inter_cap);
    i128 hp_unabsorbed_from_cap = hp_loss_cy - hp_inter_avail;
    // Absorb against highest-slab heads first (normal OS -> biz -> spec -> salary -> special gains)
    i128 hp_before_inter = hp_inter_avail;
    absorb(hp_inter_avail, h_os);
    absorb(hp_inter_avail, h_biz);
    absorb(hp_inter_avail, h_spec);
    absorb(hp_inter_avail, h_sal);
    absorb(hp_inter_avail, stcg_norm);
    absorb(hp_inter_avail, stcg_111a);
    absorb(hp_inter_avail, ltcg_112_idx_gain);
    absorb(hp_inter_avail, ltcg_112_no_idx);
    ltcg_112a_excess = clamp0(ltcg_112a - p.ltcg_112a_exempt);
    ltcg_112a_base = min128(ltcg_112a, p.ltcg_112a_exempt);
    absorb(hp_inter_avail, ltcg_112a_excess);
    ltcg_112a = ltcg_112a_base + ltcg_112a_excess;
    i128 hp_used_inter = hp_before_inter - hp_inter_avail;
    res.hp_cf_out = hp_unabsorbed_from_cap + hp_inter_avail;
    if (res.hp_cf_out > 0 && is_new) {
        warnings.push_back("NEW regime (s.115BAC) disallows inter-head HP loss set-off; Rs " + fmt_money(res.hp_cf_out) + " carried forward/lapsed.");
    }

    // 6d. Non-spec business loss vs speculative profit (s.70(1)) + Inter-head (NEVER against salary u/s 71(2A)!)
    absorb(biz_loss_cy, h_spec);
    absorb(biz_loss_cy, h_hp_pos);
    absorb(biz_loss_cy, h_os);
    absorb(biz_loss_cy, stcg_norm);
    absorb(biz_loss_cy, stcg_111a);
    absorb(biz_loss_cy, ltcg_112_idx_gain);
    absorb(biz_loss_cy, ltcg_112_no_idx);
    ltcg_112a_excess = clamp0(ltcg_112a - p.ltcg_112a_exempt);
    ltcg_112a_base = min128(ltcg_112a, p.ltcg_112a_exempt);
    absorb(biz_loss_cy, ltcg_112a_excess);
    ltcg_112a = ltcg_112a_base + ltcg_112a_excess;
    res.biz_cf_out = biz_loss_cy;
    res.spec_cf_out = spec_loss_cy;

    // 6e. Brought-forward losses (BFLA — same head only!)
    if (!is_new && bf_hp > 0) absorb(bf_hp, h_hp_pos);
    if (is_new && bf_hp > 0) {
        warnings.push_back("NEW regime (s.115BAC(2)) disallows brought-forward HP loss set-off; Rs " + fmt_money(bf_hp) + " lapses / cannot be set off.");
    }
    if (bf_biz > 0) {
        absorb(bf_biz, h_biz);
        absorb(bf_biz, h_spec);
    }
    if (bf_spec > 0) absorb(bf_spec, h_spec);
    if (bf_stcl > 0) {
        absorb(bf_stcl, stcg_norm);
        absorb(bf_stcl, stcg_111a);
        absorb(bf_stcl, ltcg_112_idx_gain);
        absorb(bf_stcl, ltcg_112_no_idx);
        ltcg_112a_excess = clamp0(ltcg_112a - p.ltcg_112a_exempt);
        ltcg_112a_base = min128(ltcg_112a, p.ltcg_112a_exempt);
        absorb(bf_stcl, ltcg_112a_excess);
        ltcg_112a = ltcg_112a_base + ltcg_112a_excess;
    }
    if (bf_ltcl > 0) {
        absorb(bf_ltcl, ltcg_112_idx_gain);
        absorb(bf_ltcl, ltcg_112_no_idx);
        ltcg_112a_excess = clamp0(ltcg_112a - p.ltcg_112a_exempt);
        ltcg_112a_base = min128(ltcg_112a, p.ltcg_112a_exempt);
        absorb(bf_ltcl, ltcg_112a_excess);
        ltcg_112a = ltcg_112a_base + ltcg_112a_excess;
    }
    res.hp_taxable = (h_hp_pos > 0 ? h_hp_pos : -hp_used_inter);
    res.biz_taxable = h_biz;
    res.biz_spec_taxable = h_spec;
    res.hp_cf_out += (!is_new ? bf_hp : 0);
    res.biz_cf_out += bf_biz;
    res.spec_cf_out += bf_spec;
    res.cg_stcl_cf_out = stcl_cy + bf_stcl;
    res.cg_ltcl_cf_out = ltcl_cy + bf_ltcl;

    res.cg_stcg_normal = stcg_norm;
    res.cg_stcg_111a = stcg_111a;
    res.cg_ltcg_112a_raw = ltcg_112a;
    res.cg_ltcg_112a_taxable = clamp0(ltcg_112a - p.ltcg_112a_exempt);
    res.cg_ltcg_112_no_idx = ltcg_112_no_idx;
    res.cg_ltcg_112_idx_gain = ltcg_112_idx_gain;
    res.cg_vda_115bbh = vda_gain;

    // 7. GROSS TOTAL INCOME (normal vs special-rate segregated!)
    // Recompute residual HP net after inter-head set-off: h_sal/h_biz/h_os already reduced by HP inter-head loss!
    i128 gti_normal = h_sal + h_hp_pos + h_biz + h_spec + stcg_norm + h_os;
    i128 gti_special = stcg_111a + ltcg_112a + ltcg_112_no_idx + ltcg_112_idx_gain + vda_gain + os_win_115bb + os_win_115bbj;
    res.gti_normal = gti_normal;
    res.gti_total = gti_normal + gti_special;
    add_w("s.14/80B(5)", "s.13", "Gross Total Income (normal + special)", res.gti_total);

    // 8. CHAPTER VI-A DEDUCTIONS (Strictly capped by gti_normal; special-rate buckets excluded!)
    i128 c80c = 0, c80ccd1b = 0, c80ccd2 = total_emp_nps, c80d_s = 0, c80d_p = 0, c80d_prev = 0;
    i128 c80e = 0, c80eeb = 0, c80g_100 = 0, c80g_50 = 0, c80g_100_lim = 0, c80g_50_lim = 0;
    i128 c80g_cash = 0, c80gg_rent = 0, c80ddb = 0, c80u_amt = 0, c80dd_amt = 0;
    bool used_80g_list = false;
    int64_t c80g_cash_disallowed_count = 0;
    bool self_senior = (age_cat == "SENIOR" || age_cat == "SUPER_SENIOR");
    bool parents_senior = false, severe_dis = false, severe_80u = false, severe_80dd = false, ddb_senior = self_senior;
    if (const JsonVal* ded = req.get("deductions"); ded && ded->is_obj()) {
        i128 nps2_ov = 0;
        if (!ded->get_money("80C", c80c, err) ||
            !ded->get_money("80CCD_1B", c80ccd1b, err) ||
            !ded->get_money("80CCD_2", nps2_ov, err) ||
            !ded->get_money("80D", c80d_s, err) ||
            !ded->get_money("80D_parents", c80d_p, err) ||
            !ded->get_money("80D_preventive", c80d_prev, err) ||
            !ded->get_money("80E", c80e, err) ||
            !ded->get_money("80EEB", c80eeb, err) ||
            !ded->get_money("80G_100_unlimited", c80g_100, err) ||
            !ded->get_money("80G_50_unlimited", c80g_50, err) ||
            !ded->get_money("80G_100_limited", c80g_100_lim, err) ||
            !ded->get_money("80G_50_limited", c80g_50_lim, err) ||
            !ded->get_money("80G_cash_portion", c80g_cash, err) ||
            !ded->get_money("80GG_rent_paid", c80gg_rent, err) ||
            !ded->get_money("80DDB", c80ddb, err) ||
            !ded->get_money("80U", c80u_amt, err) ||
            !ded->get_money("80DD", c80dd_amt, err)) return false;
        if (const JsonVal* dlist = ded->get("80G_donations"); dlist && !dlist->is_null()) {
            if (!dlist->is_arr()) {
                err = "deductions.80G_donations must be an array";
                return false;
            }
            bool has_legacy_80g = (c80g_100 > 0 || c80g_50 > 0 || c80g_100_lim > 0 || c80g_50_lim > 0 || c80g_cash > 0);
            if (has_legacy_80g && !dlist->aval.empty()) {
                err = "Specify either deductions.80G_donations list or legacy 80G_* scalar fields, not both";
                return false;
            }
            if (!dlist->aval.empty()) {
                used_80g_list = true;
            }
            auto to_upper_mode = [](std::string_view sv) -> std::string {
                std::string out;
                out.reserve(sv.size());
                for (unsigned char ch : sv) {
                    if (ch >= 'a' && ch <= 'z') out.push_back(static_cast<char>(ch - 'a' + 'A'));
                    else out.push_back(static_cast<char>(ch));
                }
                return out;
            };
            auto is_non_cash_mode = [](std::string_view m) -> bool {
                return m == "BANK" || m == "BANK_TRANSFER" || m == "UPI" || m == "CHEQUE" ||
                       m == "DD" || m == "DRAFT" || m == "CARD" || m == "CREDIT_CARD" ||
                       m == "DEBIT_CARD" || m == "NEFT" || m == "RTGS" || m == "IMPS" ||
                       m == "ELECTRONIC" || m == "ONLINE" || m == "NETBANKING";
            };
            for (const auto& item : dlist->aval) {
                if (!item.is_obj()) {
                    err = "Each deductions.80G_donations entry must be an object";
                    return false;
                }
                std::string bucket = item.get_str("bucket", "");
                std::string mode_u = to_upper_mode(item.get_str("payment_mode", ""));
                i128 amt = 0;
                if (!item.get_money("amount", amt, err, true)) return false;
                if (amt < 0) {
                    err = "deductions.80G_donations[].amount cannot be negative";
                    return false;
                }
                bool is_cash = (mode_u == "CASH");
                if (!is_cash && !is_non_cash_mode(mode_u)) {
                    err = "Invalid deductions.80G_donations[].payment_mode: " + mode_u;
                    return false;
                }
                if (bucket != "80G_100_unlimited" && bucket != "80G_50_unlimited" &&
                    bucket != "80G_100_limited" && bucket != "80G_50_limited") {
                    err = "Invalid deductions.80G_donations[].bucket: " + bucket;
                    return false;
                }
                if (is_cash && amt > p.cash_80g_lim) {
                    c80g_cash_disallowed_count++;
                    continue; // s.80G(5D): entire donation disallowed when paid in cash > Rs 2,000
                }
                if (bucket == "80G_100_unlimited") c80g_100 += amt;
                else if (bucket == "80G_50_unlimited") c80g_50 += amt;
                else if (bucket == "80G_100_limited") c80g_100_lim += amt;
                else c80g_50_lim += amt;
            }
        }
        if (nps2_ov > 0) c80ccd2 += nps2_ov;
        parents_senior = ded->get_bool("parents_senior", false);
        severe_dis = ded->get_bool("severe_disability", false);
        severe_80u = ded->get_bool("80U_severe", severe_dis);
        severe_80dd = ded->get_bool("80DD_severe", severe_dis);
        ddb_senior = ded->get_bool("ddb_senior", self_senior);
        if (ded->get_bool("is_govt_employer", false)) is_govt_emp = true;
    }

    // 80CCD(2): allowed in BOTH NEW (14% all!) and OLD (14% govt / 10% private)
    if (c80ccd2 > 0 && total_basic > 0) {
        int64_t rate = is_new ? p.rate_80ccd2_new_bps : (is_govt_emp ? p.rate_80ccd2_old_govt_bps : p.rate_80ccd2_old_priv_bps);
        res.ded_80ccd2 = min128(c80ccd2, mul_bps(total_basic, rate, false));
    } else if (c80ccd2 > 0 && total_basic == 0) {
        // If caller omitted basic_plus_da, cap at 14%/10% of gross_salary and flag warning
        int64_t rate = is_new ? p.rate_80ccd2_new_bps : (is_govt_emp ? p.rate_80ccd2_old_govt_bps : p.rate_80ccd2_old_priv_bps);
        res.ded_80ccd2 = min128(c80ccd2, mul_bps(total_gross, rate, false));
        warnings.push_back("80CCD(2) basic_plus_da omitted; provisionally capped against gross_salary.");
    }

    if (!is_new) {
        const bool self_sen_res = (is_resident && self_senior);
        res.ded_80c = min128(max128(0, c80c), p.cap_80c);
        res.ded_80ccd1b = min128(max128(0, c80ccd1b), p.cap_80ccd1b);
        i128 sb_cap = self_sen_res ? p.cap_80d_ss : p.cap_80d_sb;
        i128 pb_cap = parents_senior ? p.cap_80d_ps : p.cap_80d_pb;
        i128 prev_ok = min128(max128(0, c80d_prev), p.cap_80d_prev);
        i128 d_self_base = min128(max128(0, c80d_s), sb_cap);
        i128 d_self = min128(d_self_base + prev_ok, sb_cap);
        i128 prev_rem = clamp0(prev_ok - (d_self - d_self_base));
        i128 d_par = min128(max128(0, c80d_p) + prev_rem, pb_cap);
        res.ded_80d = d_self + d_par;
        res.ded_80e = max128(0, c80e);
        res.ded_80eeb = min128(max128(0, c80eeb), p.cap_80eeb);
        if (c80ddb > 0) {
            if (is_resident) {
                res.ded_80ddb = min128(c80ddb, ddb_senior ? p.cap_80ddb_sen : p.cap_80ddb_norm);
            } else {
                warnings.push_back("s.80DDB deduction disallowed for Non-Resident (resident individuals/HUFs only).");
            }
        }
        if (c80u_amt > 0) {
            if (is_resident) {
                res.ded_80u_dd += (severe_80u ? p.cap_80u_sev : p.cap_80u_norm);
            } else {
                warnings.push_back("s.80U deduction disallowed for Non-Resident (resident individuals only).");
            }
        }
        if (c80dd_amt > 0) {
            if (is_resident) {
                res.ded_80u_dd += (severe_80dd ? p.cap_80u_sev : p.cap_80u_norm);
            } else {
                warnings.push_back("s.80DD deduction disallowed for Non-Resident (resident individuals/HUFs only).");
            }
        }
        res.ded_80tta_ttb = self_sen_res ? min128(os_sav + os_fd, p.cap_80ttb) : min128(os_sav, p.cap_80tta);

        // Pre-80G/80GG sum for Adjusted Total Income (ATI)
        i128 pre_via = res.ded_80c + res.ded_80ccd1b + res.ded_80ccd2 + res.ded_80d +
                       res.ded_80e + res.ded_80eeb + res.ded_80ddb + res.ded_80u_dd + res.ded_80tta_ttb;
        i128 ati = clamp0(gti_normal - pre_via);
        // 80G (s.80G(5D): disallow cash > Rs 2,000 per donation)
        if (used_80g_list) {
            if (c80g_cash_disallowed_count > 0) {
                warnings.push_back("80G cash donation above Rs 2,000 disallowed under s.80G(5D) (per-donation entry rejected).");
            }
        } else if (c80g_cash > p.cash_80g_lim) {
            i128 rem_cash = c80g_cash;
            auto peel_cash = [&](i128& b) {
                i128 take = min128(rem_cash, max128(0, b));
                b -= take;
                rem_cash -= take;
            };
            // Fail-closed for legacy scalar input: peel cash from highest-benefit buckets first.
            peel_cash(c80g_100);
            peel_cash(c80g_100_lim);
            peel_cash(c80g_50);
            peel_cash(c80g_50_lim);
            warnings.push_back("80G cash donation above Rs 2,000 disallowed under s.80G(5D). Provide deductions.80G_donations list with per-donation amount and payment_mode for exact treatment.");
        }
        i128 q_limit = mul_bps(ati, 1000, false); // 10% of ATI
        i128 g100l = min128(max128(0, c80g_100_lim), q_limit);
        i128 rem_q = clamp0(q_limit - g100l);
        i128 g50l = mul_bps(min128(max128(0, c80g_50_lim), rem_q), 5000, false);
        res.ded_80g = max128(0, c80g_100) + mul_bps(max128(0, c80g_50), 5000, false) + g100l + g50l;
        // 80GG (only if no HRA received from employer!)
        if (c80gg_rent > 0 && total_hra_received == 0) {
            i128 a1 = p.cap_80gg_mo * 12;
            i128 a2 = mul_bps(ati, 2500, false);
            i128 a3 = clamp0(c80gg_rent - mul_bps(ati, 1000, false));
            res.ded_80gg = min128(a1, min128(a2, a3));
            if (g100l > 0 || g50l > 0) {
                oqs.push_back("OQ-80G-80GG: Simultaneous 80G (10% ATI) and 80GG claims have circular statutory order; default applied 80G before 80GG (ADR-011).");
            }
        } else if (c80gg_rent > 0 && total_hra_received > 0) {
            warnings.push_back("s.80GG deduction disallowed because HRA was received from employer (even if exempt HRA is Rs 0).");
        }
        i128 total_via_raw = pre_via + res.ded_80g + res.ded_80gg;
        res.chapter_via_total = min128(total_via_raw, gti_normal);
    } else {
        res.chapter_via_total = min128(res.ded_80ccd2, gti_normal);
    }
    if (res.chapter_via_total > 0) {
        add_w("Ch.VI-A", "Ch.VIII", "Allowed Chapter VI-A deductions (normal GTI capped)", -res.chapter_via_total);
    }

    // 9. TAXABLE INCOME & SECTION 288A ROUNDING
    i128 ti_normal_raw = clamp0(gti_normal - res.chapter_via_total);
    i128 special_taxable_sum = stcg_111a + res.cg_ltcg_112a_taxable + ltcg_112_no_idx + ltcg_112_idx_gain + vda_gain + os_win_115bb + os_win_115bbj;
    // Note: s.288A rounds Total Income (excluding Rs 1.25L exempt 112A? Keep exact match with LIABILITY_FY2526 for M1 when special==0!)
    res.ti_before_round = ti_normal_raw + special_taxable_sum;
    res.ti_rounded = round_288a(res.ti_before_round);
    // Keep normal TI aligned with rounding adjustment when special income is zero (exact M1 parity)
    i128 round_delta = res.ti_rounded - res.ti_before_round;
    i128 ti_normal = clamp0(ti_normal_raw + (special_taxable_sum == 0 ? round_delta : 0));
    res.ti_normal = ti_normal;
    add_w("s.288A", "s.516", "Rounded Total Income (nearest Rs 10)", res.ti_rounded);

    // 10. UNUSED BASIC EXEMPTION SHIFT (Resident Individual ONLY, highest-rate CG first!)
    i128 t_111a_base = stcg_111a;
    i128 t_112_idx_base = ltcg_112_idx_gain;
    i128 t_112_base = ltcg_112_no_idx;
    i128 t_112a_base = res.cg_ltcg_112a_taxable;
    if (is_resident && ti_normal < basic_exemp) {
        i128 unused = basic_exemp - ti_normal;
        i128 shifted = 0;
        auto shift_one = [&](i128& amt) {
            i128 u = min128(unused, amt);
            amt -= u; unused -= u; shifted += u;
        };
        // Tax-optimal shift: 20% indexed/111A first, then 12.5% 112, then 12.5% 112A!
        shift_one(t_112_idx_base);
        shift_one(t_111a_base);
        shift_one(t_112_base);
        shift_one(t_112a_base);
        res.basic_exemp_shifted = shifted;
        if (shifted > 0) add_w("s.111A/112/112A", "s.196-198", "Unused basic exemption shifted to CG (optimal)", shifted);
    }

    // 11. SLAB TAX + AGRICULTURAL PARTIAL INTEGRATION
    if (is_resident && agri_inc > p.agri_thr && ti_normal > basic_exemp) {
        res.agri_integrated = true;
        res.slab_tax = clamp0(compute_slab_tax(ti_normal + agri_inc, slabs) - compute_slab_tax(basic_exemp + agri_inc, slabs));
        add_w("FA2025 s.2", "Sch.I", "Slab tax with agricultural partial integration", res.slab_tax);
    } else {
        res.slab_tax = compute_slab_tax(ti_normal, slabs);
        add_w(is_new ? "s.115BAC" : "FA2025", is_new ? "s.202" : "Sch.I", "Normal income slab tax", res.slab_tax);
    }

    // 12. SPECIAL RATE TAX
    res.tax_111a = mul_bps(t_111a_base, p.stcg_111a_bps, true);
    res.tax_112a = mul_bps(t_112a_base, p.ltcg_112a_bps, true);
    res.tax_112 = mul_bps(t_112_base, p.ltcg_112_no_idx_bps, true) + mul_bps(t_112_idx_base, p.ltcg_112_idx_bps, true);
    res.tax_vda = mul_bps(vda_gain, p.vda_bps, true);
    res.tax_115bb = mul_bps(os_win_115bb, p.win_115bb_bps, true);
    res.tax_115bbj = mul_bps(os_win_115bbj, p.win_115bbj_bps, true);
    res.special_rate_tax = res.tax_111a + res.tax_112a + res.tax_112 + res.tax_vda + res.tax_115bb + res.tax_115bbj;
    if (res.special_rate_tax > 0) {
        add_w("s.111A/112/112A/115BB*", "s.194-198", "Special-rate tax (CG / VDA / Winnings)", res.special_rate_tax);
    }

    // 13. REBATE u/s 87A & MARGINAL RELIEF
    // Threshold (Rs 12L new / Rs 5L old) applies to TOTAL income (res.ti_rounded), including CG/special-rate heads.
    // Finance Act 2025 excludes all special-rate tax in NEW regime; OLD regime excludes ONLY s.112A tax per s.112A(6).
    if (is_resident) {
        i128 reb_lim = is_new ? p.reb_new_lim : p.reb_old_lim;
        i128 reb_max = is_new ? p.reb_new_max : p.reb_old_max;
        i128 reb_tax_base = is_new ? res.slab_tax : clamp0(res.slab_tax + res.special_rate_tax - res.tax_112a);
        if (res.ti_rounded <= reb_lim) {
            res.rebate_87a = min128(reb_tax_base, reb_max);
            if (is_new && res.rebate_87a > 0 && res.special_rate_tax > 0) {
                warnings.push_back("Finance Act 2025: s.87A rebate applies only to normal slab tax, NOT special-rate CG/VDA/winnings.");
            } else if (!is_new && res.rebate_87a > 0 && res.tax_112a > 0) {
                warnings.push_back("Old regime: s.87A rebate excludes LTCG u/s 112A tax (s.112A(6)); STCG 111A and LTCG 112 remain eligible.");
            }
            if (!is_new && res.rebate_87a > 0 && (res.tax_vda + res.tax_115bb + res.tax_115bbj) > 0) {
                warnings.push_back("NEEDS_VERIFICATION (R-LIAB-17): Old-regime s.87A eligibility against VDA (115BBH) / winnings (115BB/115BBJ) should be confirmed against official ITD utility.");
            }
        } else if (is_new) {
            i128 excess = res.ti_rounded - reb_lim;
            if (res.slab_tax > excess) {
                res.marginal_relief_87a = res.slab_tax - excess;
                if (res.special_rate_tax > 0) {
                    warnings.push_back("NEEDS_VERIFICATION (s.87A proviso): NEW regime marginal relief with special-rate income uses total income excess over Rs 12L against normal slab tax; confirm against official ITD calculator.");
                }
            }
        }
        if (res.rebate_87a > 0) add_w("s.87A", "s.156", is_new ? "Rebate u/s 87A (normal income)" : "Rebate u/s 87A (excl. s.112A)", -res.rebate_87a);
        if (res.marginal_relief_87a > 0) add_w("s.87A(proviso)", "s.156", "Marginal relief u/s 87A", -res.marginal_relief_87a);
    }
    i128 reb_total = res.rebate_87a + res.marginal_relief_87a;
    i128 normal_tax_after_rebate = clamp0(res.slab_tax - min128(res.slab_tax, reb_total));
    res.tax_after_rebate = clamp0(res.slab_tax + res.special_rate_tax - reb_total);

    // 14. SURCHARGE (15% cap on 111A/112A/112/dividends) + EXACT MARGINAL RELIEF (50L/1Cr/2Cr/5Cr)
    res.surcharge_bracket_bps = surcharge_bracket_rate(res.ti_rounded, p, is_new);
    if (res.ti_rounded > 5000000 * PAISE && res.tax_after_rebate > 0) {
        // Pro-rata dividend share of normal income (conservative statutory allocation)
        i128 div_share = (h_os > 0 && gti_normal > 0) ? min128(os_div, min128(h_os, ti_normal)) : 0;
        i128 div_tax = (ti_normal > 0 && div_share > 0) ? mul_frac_down(normal_tax_after_rebate, div_share, ti_normal) : 0;
        i128 capped_inc = t_111a_base + t_112a_base + t_112_base + t_112_idx_base + div_share;
        i128 capped_tax = res.tax_111a + res.tax_112a + res.tax_112 + div_tax;
        i128 uncapped_inc = clamp0(res.ti_rounded - capped_inc);
        i128 uncapped_tax = clamp0(res.tax_after_rebate - capped_tax);

        res.surcharge_before_relief = raw_surcharge_exact(capped_tax, uncapped_tax, capped_inc, uncapped_inc, p, is_new);
        i128 total_with_sc = res.tax_after_rebate + res.surcharge_before_relief;

        // Check exact marginal relief at the highest crossed surcharge threshold
        i128 crossed_thr = 0;
        for (const auto& b : p.sc_bands) {
            if (res.ti_rounded > b.above) {
                int64_t rb = is_new ? b.rate_new_bps : b.rate_old_bps;
                int64_t prev_rb = surcharge_bracket_rate(b.above, p, is_new);
                if (rb > prev_rb) crossed_thr = b.above;
            }
        }
        if (crossed_thr > 0) {
            i128 excess = res.ti_rounded - crossed_thr;
            // Remove excess income from highest marginal uncapped normal slice first (matches ITD utility order)
            i128 unc_inc_at_k = uncapped_inc;
            i128 cap_inc_at_k = capped_inc;
            i128 ti_norm_at_k = ti_normal;
            i128 rem_ex = excess;
            if (rem_ex > 0 && ti_norm_at_k > 0) {
                i128 cut = min128(rem_ex, ti_norm_at_k);
                i128 non_div_norm = clamp0(ti_norm_at_k - div_share);
                i128 cut_non_div = min128(cut, non_div_norm);
                unc_inc_at_k = clamp0(unc_inc_at_k - cut_non_div);
                i128 cut_div = cut - cut_non_div;
                cap_inc_at_k = clamp0(cap_inc_at_k - cut_div);
                ti_norm_at_k -= cut;
                rem_ex -= cut;
            }
            if (rem_ex > 0) {
                i128 cut_u = min128(rem_ex, unc_inc_at_k);
                unc_inc_at_k -= cut_u; rem_ex -= cut_u;
                cap_inc_at_k = clamp0(cap_inc_at_k - rem_ex);
            }
            // Compute tax at threshold K
            i128 slab_at_k = compute_slab_tax(ti_norm_at_k, slabs);
            if (is_resident && agri_inc > p.agri_thr && ti_norm_at_k > basic_exemp) {
                slab_at_k = clamp0(compute_slab_tax(ti_norm_at_k + agri_inc, slabs) - compute_slab_tax(basic_exemp + agri_inc, slabs));
            }
            i128 reb_lim_k = is_new ? p.reb_new_lim : p.reb_old_lim;
            i128 reb_max_k = is_new ? p.reb_new_max : p.reb_old_max;
            i128 reb_at_k = (is_resident && crossed_thr <= reb_lim_k)
                ? min128(slab_at_k, reb_max_k) : 0;
            i128 norm_tax_at_k = clamp0(slab_at_k - reb_at_k);
            // Scale special tax proportionally only if rem_ex ate into special buckets
            i128 spec_tot_inc = res.ti_rounded - ti_normal;
            i128 spec_at_k_inc = clamp0(crossed_thr - ti_norm_at_k);
            i128 spec_tax_at_k = (spec_tot_inc > 0 && spec_at_k_inc < spec_tot_inc)
                ? mul_frac_down(res.special_rate_tax, spec_at_k_inc, spec_tot_inc)
                : res.special_rate_tax;
            i128 cap_tax_at_k = (capped_inc > 0 && cap_inc_at_k < capped_inc)
                ? mul_frac_down(capped_tax, cap_inc_at_k, capped_inc)
                : capped_tax;
            i128 unc_tax_at_k = clamp0(norm_tax_at_k + spec_tax_at_k - cap_tax_at_k);
            i128 sc_at_k = raw_surcharge_exact(cap_tax_at_k, unc_tax_at_k, cap_inc_at_k, unc_inc_at_k, p, is_new);
            i128 cap_allowed = norm_tax_at_k + spec_tax_at_k + sc_at_k + excess;
            if (total_with_sc > cap_allowed) {
                res.marginal_relief_surcharge = min128(res.surcharge_before_relief, total_with_sc - cap_allowed);
            }
        }
        res.surcharge = clamp0(res.surcharge_before_relief - res.marginal_relief_surcharge);
        add_w("FA2025", "Sch.I", "Surcharge (net of marginal relief & 15% cap)", res.surcharge);
    }

    // 15. HEALTH & EDUCATION CESS (4%), RELIEFS (s.89(1), s.90/91 FTC Form 67) & SECTION 288B ROUNDING
    i128 base_plus_sc = res.tax_after_rebate + res.surcharge;
    res.cess = mul_bps(base_plus_sc, p.cess_bps, true);
    res.total_tax_before_round = base_plus_sc + res.cess;
    i128 tax_gross_rounded = round_288b(res.total_tax_before_round);

    i128 rel89 = 0, ftc_in = 0;
    if (const JsonVal* cr_rel = req.get("credits"); cr_rel && cr_rel->is_obj()) {
        if (!cr_rel->get_money("relief_89_1", rel89, err) ||
            !cr_rel->get_money("ftc_form67", ftc_in, err)) return false;
    }
    res.relief_89_1 = min128(max128(0, rel89), tax_gross_rounded);
    if (res.relief_89_1 > 0) {
        add_w("s.89(1)", "s.157", "Salary arrears relief (Form 10E required)", -res.relief_89_1);
        warnings.push_back("s.89(1) relief claimed: Form 10E must be filed online before submitting the ITR.");
    }
    i128 after_89 = clamp0(tax_gross_rounded - res.relief_89_1);
    res.ftc_form67 = min128(max128(0, ftc_in), after_89);
    if (res.ftc_form67 > 0) {
        add_w("s.90/91", "s.159-160", "Foreign Tax Credit (Form 67 required)", -res.ftc_form67);
        warnings.push_back("Foreign Tax Credit claimed: Form 67 and overseas tax statement required before due date.");
    }
    res.total_tax = round_288b(clamp0(after_89 - res.ftc_form67));
    add_w("FA2025", "Sch.I", "Health & Education Cess (4%)", res.cess);
    add_w("s.288B", "s.517", "Total Tax Liability (net of reliefs, rounded u/s 288B)", res.total_tax);

    // 16. COMPLIANCE: s.234A, 234B, 234C, 234F, 244A
    i128 tds = 0, tcs = 0, adv_q1 = 0, adv_q2 = 0, adv_q3 = 0, adv_q4 = 0, sat = 0;
    std::string filing_date = p.default_filing_date;
    // Finance Act 2026: salaried/non-biz = 31 Jul; non-audit biz/profession = 31 Aug; audit (s.44AB) = 31 Oct.
    std::string due_date = has_biz
        ? (res.audit_44ab_required ? p.default_due_audit : p.default_due_non_audit_biz)
        : p.default_due_non_audit;
    bool adv_total_only = false;
    if (const JsonVal* cr = req.get("credits"); cr && cr->is_obj()) {
        i128 adv_tot_in = 0;
        if (!cr->get_money("tds", tds, err) ||
            !cr->get_money("tcs", tcs, err) ||
            !cr->get_money("advance_tax", adv_tot_in, err) ||
            !cr->get_money("advance_q1", adv_q1, err) ||
            !cr->get_money("advance_q2", adv_q2, err) ||
            !cr->get_money("advance_q3", adv_q3, err) ||
            !cr->get_money("advance_q4", adv_q4, err) ||
            !cr->get_money("self_assessment_tax", sat, err)) return false;
        if (adv_tot_in > 0 && adv_q1 == 0 && adv_q2 == 0 && adv_q3 == 0 && adv_q4 == 0) {
            adv_q4 = adv_tot_in;
            adv_total_only = true;
        }
    }
    if (const JsonVal* fl = req.get("filing"); fl && fl->is_obj()) {
        std::string fd = fl->get_str("filing_date");
        std::string dd = fl->get_str("due_date");
        if (!fd.empty()) filing_date = fd;
        if (!dd.empty()) due_date = dd;
    }
    i128 adv_total = max128(0, adv_q1) + max128(0, adv_q2) + max128(0, adv_q3) + max128(0, adv_q4);
    i128 assessed_tax = clamp0(res.total_tax - max128(0, tds) - max128(0, tcs));
    int64_t late_months = months_delay(due_date, filing_date);
    bool is_late = (late_months > 0);
    bool belated_closed = (filing_type != "REVISED" && months_delay(p.belated_deadline, filing_date) > 0);
    bool revised_closed = (filing_type == "REVISED" && months_delay(p.revised_deadline, filing_date) > 0);
    bool is_belated = (filing_type == "BELATED" || (filing_type != "REVISED" && is_late));
    if (filing_type == "BELATED" && !is_late) {
        warnings.push_back("filing_date <= due_date while return_type='BELATED'; zero s.234A/234F levied.");
    }
    res.filing_date = filing_date;
    res.due_date = due_date;
    res.is_belated = is_belated;
    if (filing_type == "REVISED") {
        res.filing_window_status = revised_closed ? "REVISED_WINDOW_CLOSED" : "REVISED_WINDOW_OPEN";
    } else if (belated_closed) {
        res.filing_window_status = "BELATED_WINDOW_CLOSED";
    } else if (is_belated) {
        res.filing_window_status = "BELATED";
    } else {
        res.filing_window_status = "TIMELY";
    }

    // 234F late fee (only when filing_date > due_date)
    if (is_late && res.ti_rounded > basic_exemp) {
        res.fee_234f = (res.ti_rounded > p.c234f_thr) ? p.c234f_high : p.c234f_low;
    }
    // 234A interest on late filing (only when filing_date > due_date)
    i128 shortfall_234a = floor_100(clamp0(assessed_tax - adv_total - max128(0, sat)));
    if (is_late && shortfall_234a > 0) {
        res.interest_234a = mul_bps(shortfall_234a, p.c234_rate_bps * late_months, false);
    }
    // 234B interest (waived for RESIDENT senior citizen without PGBP u/s 207(2), and never charged before tax year ends u/s 234B(1))
    bool senior_exempt_adv = (is_resident && self_senior && !has_biz);
    bool year_ended = (months_delay(p.fy_end_date, filing_date) > 0);
    if (year_ended && !senior_exempt_adv && assessed_tax >= p.c234b_min_tax && adv_total * 10000 < assessed_tax * p.c234b_thr_bps) {
        int64_t m234b = max128(1, months_delay(p.fy_end_date, filing_date));
        i128 base_b = floor_100(clamp0(assessed_tax - adv_total));
        res.interest_234b = mul_bps(base_b, p.c234_rate_bps * m234b, false);
    }
    // 234C quarterly deferment interest (only for quarters whose due date has passed on filing_date)
    if (!senior_exempt_adv && assessed_tax >= p.c234b_min_tax && !adv_total_only) {
        bool only_presumptive = (has_biz && (b_44ad > 0 || b_44ada > 0) &&
                                 b_reg == 0 && b_spec == 0 && !res.has_biz_reg_input &&
                                 res.salary_net == 0 && h_hp_pos == 0 && h_os == 0);
        int fy_y = static_cast<int>(p.age_ref_year), fy_m = 3, fy_d = 31;
        if (!parse_ymd(p.fy_end_date, fy_y, fy_m, fy_d)) {
            fy_y = static_cast<int>(p.age_ref_year);
        }
        std::string q1_due = std::to_string(fy_y - 1) + "-06-15";
        std::string q2_due = std::to_string(fy_y - 1) + "-09-15";
        std::string q3_due = std::to_string(fy_y - 1) + "-12-15";
        std::string q4_due = std::to_string(fy_y) + "-03-15";
        // Safe-harbor excludes CG & lottery/gaming windfalls
        i128 c234c_tax = clamp0(assessed_tax - res.tax_111a - res.tax_112a - res.tax_112 - res.tax_115bb - res.tax_115bbj);
        if (only_presumptive) {
            if (months_delay(q4_due, filing_date) > 0) {
                i128 s4 = floor_100(clamp0(mul_bps(c234c_tax, p.q4_tgt_bps, false) - adv_total));
                if (s4 > 0) res.interest_234c += mul_bps(s4, p.c234_rate_bps, false);
            }
        } else {
            i128 cum1 = adv_q1, cum2 = adv_q1 + adv_q2, cum3 = cum2 + adv_q3, cum4 = cum3 + adv_q4;
            if (months_delay(q1_due, filing_date) > 0 && cum1 * 10000 < c234c_tax * p.q1_safe_bps) {
                i128 sh = floor_100(clamp0(mul_bps(c234c_tax, p.q1_tgt_bps, false) - cum1));
                res.interest_234c += mul_bps(sh, p.c234_rate_bps * 3, false);
            }
            if (months_delay(q2_due, filing_date) > 0 && cum2 * 10000 < c234c_tax * p.q2_safe_bps) {
                i128 sh = floor_100(clamp0(mul_bps(c234c_tax, p.q2_tgt_bps, false) - cum2));
                res.interest_234c += mul_bps(sh, p.c234_rate_bps * 3, false);
            }
            if (months_delay(q3_due, filing_date) > 0 && cum3 * 10000 < c234c_tax * p.q3_tgt_bps) {
                i128 sh = floor_100(clamp0(mul_bps(c234c_tax, p.q3_tgt_bps, false) - cum3));
                res.interest_234c += mul_bps(sh, p.c234_rate_bps * 3, false);
            }
            if (months_delay(q4_due, filing_date) > 0 && cum4 * 10000 < c234c_tax * p.q4_tgt_bps) {
                i128 sh = floor_100(clamp0(mul_bps(c234c_tax, p.q4_tgt_bps, false) - cum4));
                res.interest_234c += mul_bps(sh, p.c234_rate_bps * 1, false);
            }
        }
    }

    res.taxes_paid = max128(0, tds) + max128(0, tcs) + adv_total + max128(0, sat);
    res.total_payable_with_interest = res.total_tax + res.interest_234a + res.interest_234b + res.interest_234c + res.fee_234f;
    if (res.total_payable_with_interest >= res.taxes_paid) {
        res.net_tax_payable = res.total_payable_with_interest - res.taxes_paid;
        res.refund_due = 0;
    } else {
        res.net_tax_payable = 0;
        res.refund_due = res.taxes_paid - res.total_payable_with_interest;
        // 244A refund interest (if refund >= 10% of total_tax and delay months > 0)
        if (res.total_tax > 0 && res.refund_due * 10000 >= res.total_tax * p.c244a_min_ref_bps) {
            std::string ref_end = std::to_string(p.age_ref_year) + "-09-30";
            int64_t r_months = months_delay(is_belated ? filing_date : (std::to_string(p.age_ref_year) + "-04-01"), ref_end);
            if (r_months > 0) {
                res.refund_interest_244a = mul_bps(floor_100(res.refund_due), p.c244a_rate_bps * r_months, false);
            }
        }
    }

    if (res.gti_total > 0) {
        res.effective_rate_bps = static_cast<int64_t>((res.total_tax * 10000) / res.gti_total);
    }
    return true;
}

static void select_itr_form(const JsonVal& req, const EngineOutput& out, const RegimeResult& ref,
                            std::string& form, std::vector<std::string>& reasons) {
    reasons.clear();
    bool has_biz_reg = (ref.has_biz_reg_input || ref.biz_regular != 0 || ref.biz_speculative != 0);
    bool has_presumptive = (ref.biz_44ad > 0 || ref.biz_44ada > 0);
    bool has_cg = (ref.cg_stcg_normal > 0 || ref.cg_stcg_111a > 0 || ref.cg_ltcg_112a_raw > 0 ||
                   ref.cg_ltcg_112_no_idx > 0 || ref.cg_ltcg_112_idx_gain > 0 || ref.cg_vda_115bbh > 0 ||
                   ref.cg_stcl_cf_out > 0 || ref.cg_ltcl_cf_out > 0);
    bool only_small_112a = has_cg && ref.cg_stcg_normal == 0 && ref.cg_stcg_111a == 0 &&
                           ref.cg_ltcg_112_no_idx == 0 && ref.cg_ltcg_112_idx_gain == 0 &&
                           ref.cg_vda_115bbh == 0 && ref.cg_stcl_cf_out == 0 && ref.cg_ltcl_cf_out == 0 &&
                           ref.cg_ltcg_112a_raw <= 125000 * PAISE;
    size_t hp_count = 0;
    if (const JsonVal* hps = req.get("house_properties"); hps && hps->is_arr()) hp_count = hps->aval.size();

    bool director = false, unlisted = false, foreign = false, agri_high = false;
    if (const JsonVal* sc = req.get("complexity"); sc && sc->is_obj()) {
        director = sc->get_bool("company_director", false);
        unlisted = sc->get_bool("unlisted_equity", false);
        foreign = sc->get_bool("foreign_assets_or_income", false);
    }
    if (const JsonVal* os = req.get("other_sources"); os && os->is_obj()) {
        i128 ag = 0; std::string e;
        if (os->get_money("agricultural_income", ag, e) && ag > 5000 * PAISE) agri_high = true;
    }

    if (has_biz_reg ||
        (has_presumptive && ((has_cg && !only_small_112a) || hp_count > 2 || ref.ti_rounded > 5000000 * PAISE ||
                             out.residency != "ROR" || foreign || director || unlisted || agri_high ||
                             ref.os_winnings_115bb > 0 || ref.os_online_games_115bbj > 0 || ref.hp_cf_out > 0))) {
        form = "ITR-3";
        if (has_biz_reg) reasons.push_back("Regular business / F&O / speculative income requires ITR-3");
        if (has_presumptive && has_cg && !only_small_112a) reasons.push_back("Presumptive business combined with capital gains beyond s.112A Rs 1.25L requires ITR-3");
        if (has_presumptive && hp_count > 2) reasons.push_back("More than two house properties with business income requires ITR-3");
        if (has_presumptive && out.residency != "ROR") reasons.push_back("RNOR / Non-Resident with business income cannot file ITR-4");
        return;
    }
    if (has_presumptive) {
        form = "ITR-4 (Sugam)";
        reasons.push_back("Presumptive 44AD/44ADA ROR individual, <=2 HP (CBDT Notif 45/2026), income <= Rs 50L");
        if (only_small_112a) reasons.push_back("LTCG u/s 112A <= Rs 1.25L with zero losses allowed in ITR-4 (verify final CBDT utility)");
        return;
    }
    bool need_itr2 = false;
    if (out.residency != "ROR") { need_itr2 = true; reasons.push_back("RNOR / Non-Resident cannot file ITR-1"); }
    if (ref.ti_rounded > 5000000 * PAISE) { need_itr2 = true; reasons.push_back("Total income exceeds Rs 50 lakh"); }
    if (hp_count > 2) { need_itr2 = true; reasons.push_back("More than two house properties (CBDT Notif 45/2026 AY 2026-27 cap is 2)"); }
    if (has_cg && !only_small_112a) { need_itr2 = true; reasons.push_back("Capital gains / VDA / carried-forward capital loss"); }
    if (director) { need_itr2 = true; reasons.push_back("Director in a company"); }
    if (unlisted) { need_itr2 = true; reasons.push_back("Held unlisted equity shares"); }
    if (foreign) { need_itr2 = true; reasons.push_back("Foreign assets or foreign income (Schedule FA)"); }
    if (agri_high) { need_itr2 = true; reasons.push_back("Agricultural income exceeds Rs 5,000"); }
    if (ref.os_winnings_115bb > 0 || ref.os_online_games_115bbj > 0) { need_itr2 = true; reasons.push_back("Special-rate lottery / online gaming income"); }
    if (ref.hp_cf_out > 0) { need_itr2 = true; reasons.push_back("Carry-forward house property loss"); }

    if (need_itr2) {
        form = "ITR-2";
    } else {
        form = "ITR-1 (Sahaj)";
        reasons.push_back("ROR individual, income <= Rs 50L, salary + <=2 HP (CBDT Notif 45/2026) + other sources");
        if (only_small_112a) reasons.push_back("LTCG u/s 112A <= Rs 1.25L with zero losses (Budget 2025 / Notif 45/2026; verify CBDT utility)");
    }
}

static EngineOutput compute_request(const JsonVal& req, const Params& p) {
    auto t0 = std::chrono::steady_clock::now();
    EngineOutput out;
    if (!req.is_obj()) {
        out.error_code = "INPUT_NOT_OBJECT";
        out.error_msg = "Request must be a JSON object";
        return out;
    }
    const JsonVal* tp = req.get("taxpayer");
    std::string dob = tp ? tp->get_str("dob", "1995-06-15") : "1995-06-15";
    out.residency = tp ? tp->get_str("residency", "ROR") : "ROR";
    for (char& ch : out.residency) {
        if (ch >= 'a' && ch <= 'z') ch = static_cast<char>(ch - 'a' + 'A');
    }
    out.age_cat = derive_age_cat(dob, p.age_ref_year);
    std::string regime_req = req.get_str("regime", "BOTH");
    const JsonVal* fl = req.get("filing");
    out.filing_type = fl ? fl->get_str("return_type", "ORIGINAL") : "ORIGINAL";

    std::string err;
    if (regime_req == "BOTH" || regime_req == "NEW") {
        out.has_new = true;
        if (!compute_one_regime(req, p, true, out.age_cat, out.residency, out.filing_type, out.r_new, out.warnings, out.open_questions, err)) {
            out.error_code = "INPUT_INVALID";
            out.error_msg = err;
            return out;
        }
    }
    if (regime_req == "BOTH" || regime_req == "OLD") {
        out.has_old = true;
        if (!compute_one_regime(req, p, false, out.age_cat, out.residency, out.filing_type, out.r_old, out.warnings, out.open_questions, err)) {
            out.error_code = "INPUT_INVALID";
            out.error_msg = err;
            return out;
        }
    }
    // Deduplicate warnings
    std::sort(out.warnings.begin(), out.warnings.end());
    out.warnings.erase(std::unique(out.warnings.begin(), out.warnings.end()), out.warnings.end());
    std::sort(out.open_questions.begin(), out.open_questions.end());
    out.open_questions.erase(std::unique(out.open_questions.begin(), out.open_questions.end()), out.open_questions.end());

    const RegimeResult& ref = out.has_new ? out.r_new : out.r_old;
    out.filing_date = ref.filing_date;
    out.due_date = ref.due_date;
    out.is_belated = ref.is_belated;
    out.filing_window_status = ref.filing_window_status;

    // Comparison with R16 belated / window-closed guard! Any filing after due date is treated as belated.
    bool revised_after_due = (out.filing_type == "REVISED" && months_delay(out.due_date, out.filing_date) > 0);
    if (out.filing_window_status == "BELATED_WINDOW_CLOSED") {
        out.recommendation_suppressed = true;
        out.suppression_reason = "BELATED_WINDOW_CLOSED_ITRU_ONLY";
        out.warnings.push_back(
            "Belated return window closed on " + p.belated_deadline +
            ". Non-filers may only file an Updated Return (ITR-U u/s 139(8A) with additional tax u/s 140B; cannot be used to claim a refund). "
            "Revised returns for already-filed returns remain open till " + p.revised_deadline + "."
        );
    } else if (out.filing_window_status == "REVISED_WINDOW_CLOSED") {
        out.recommendation_suppressed = true;
        out.suppression_reason = "REVISED_WINDOW_CLOSED";
        out.warnings.push_back(
            "Revised return window closed on " + p.revised_deadline +
            ". Only Updated Return (ITR-U u/s 139(8A); cannot claim a refund) may be available if eligible."
        );
    } else if (out.filing_window_status == "REVISED_WINDOW_OPEN" && revised_after_due && out.has_new && out.has_old) {
        out.recommendation_suppressed = true;
        out.suppression_reason = "REVISED_AFTER_DUE_DATE_REGIME_LOCKED";
        out.warnings.push_back(
            "Revised return window (s.139(5)) is open till " + p.revised_deadline +
            " only if an original return was already filed; regime choice cannot switch to OLD after the s.139(1) due date."
        );
    } else if (out.is_belated && out.has_new && out.has_old) {
        out.recommendation_suppressed = true;
        out.suppression_reason = "BELATED_REGIME_CHOICE_NEEDS_CA";
        out.warnings.push_back(
            "Belated return (filed " + out.filing_date + " after due date " + out.due_date +
            "): regime choice restriction applies under s.115BAC(6); both totals shown without recommending OLD."
        );
    } else if (out.has_new && out.has_old) {
        if (out.r_new.total_tax < out.r_old.total_tax) {
            out.cheaper_regime = "NEW";
            out.savings_rupees = out.r_old.total_tax - out.r_new.total_tax;
        } else if (out.r_old.total_tax < out.r_new.total_tax) {
            out.cheaper_regime = "OLD";
            out.savings_rupees = out.r_new.total_tax - out.r_old.total_tax;
        } else {
            out.cheaper_regime = "EQUAL";
            out.savings_rupees = 0;
        }
    } else {
        out.recommendation_suppressed = true;
        out.suppression_reason = "SINGLE_REGIME_REQUESTED";
    }

    select_itr_form(req, out, ref, out.itr_form, out.itr_reasons);

    // 0.001% CA Escalation triggers from complex statutory signals
    if (ref.audit_44ab_required) out.ca_escalation_reasons.push_back("STATUTORY_TAX_AUDIT_44AB: Form 3CA/3CB-3CD requires practicing CA signature (DSC + UDIN).");
    if (const JsonVal* sc = req.get("complexity"); sc && sc->is_obj()) {
        if (sc->get_bool("search_or_reassessment_notice", false)) out.ca_escalation_reasons.push_back("ASSESSMENT_148_132: Search/seizure or s.148 reassessment notice requires CA/counsel representation.");
        if (sc->get_bool("itat_or_hc_appeal", false)) out.ca_escalation_reasons.push_back("LITIGATION_APPEAL: CIT(A)/ITAT/High Court appeal involves binding precedent strategy.");
        if (sc->get_bool("unexplained_cash_credit_68_69", false)) out.ca_escalation_reasons.push_back("SEC_68_69_115BBE: Unexplained credit/investment scrutiny requires evidentiary CA defense.");
        if (sc->get_bool("transfer_pricing_or_pe", false)) out.ca_escalation_reasons.push_back("TRANSFER_PRICING_DTAA_PE: International PE / Form 3CEB transfer pricing requires specialist CA.");
        if (sc->get_bool("foreign_trust_or_undisclosed_fa", false)) out.ca_escalation_reasons.push_back("SCHEDULE_FA_TRUST: Foreign trust / Black Money Act exposure requires specialist CA.");
        if (sc->get_bool("slump_sale_or_restructuring", false)) out.ca_escalation_reasons.push_back("RESTRUCTURING_50B: Slump sale / corporate merger valuation requires CA/valuer report.");
    }

    auto t1 = std::chrono::steady_clock::now();
    out.compute_us = std::chrono::duration_cast<std::chrono::microseconds>(t1 - t0).count();
    out.ok = true;
    return out;
}

static void write_regime_json(std::string& o, const RegimeResult& r) {
    o.push_back('{');
    j_kv_str(o, "regime", r.regime);
    j_kv_str(o, "status", "CALCULATED_UNAPPROVED");
    j_kv_money(o, "gross_salary", r.gross_salary);
    j_kv_money(o, "perquisites", r.perquisites);
    j_kv_money(o, "hra_exempt", r.hra_exempt);
    j_kv_money(o, "standard_deduction", r.std_deduction);
    j_kv_money(o, "professional_tax", r.prof_tax);
    j_kv_money(o, "salary_net", r.salary_net);
    j_kv_money(o, "hp_net_raw", r.hp_net_raw);
    j_kv_money(o, "hp_taxable", r.hp_taxable);
    j_kv_money(o, "hp_cf_out", r.hp_cf_out);
    j_kv_money(o, "biz_44ad", r.biz_44ad);
    j_kv_money(o, "biz_44ada", r.biz_44ada);
    j_kv_money(o, "biz_regular", r.biz_regular);
    j_kv_money(o, "biz_speculative", r.biz_speculative);
    j_kv_money(o, "biz_taxable", r.biz_taxable);
    j_kv_money(o, "biz_cf_out", r.biz_cf_out);
    j_kv_money(o, "spec_cf_out", r.spec_cf_out);
    j_kv_money(o, "cg_stcg_normal", r.cg_stcg_normal);
    j_kv_money(o, "cg_stcg_111a", r.cg_stcg_111a);
    j_kv_money(o, "cg_ltcg_112a_raw", r.cg_ltcg_112a_raw);
    j_kv_money(o, "cg_ltcg_112a_taxable", r.cg_ltcg_112a_taxable);
    j_kv_money(o, "cg_ltcg_112_no_index", r.cg_ltcg_112_no_idx);
    j_kv_money(o, "cg_ltcg_112_indexed", r.cg_ltcg_112_idx_gain);
    j_kv_money(o, "cg_prop_no_index_tax", r.cg_prop_choice_no_idx_tax);
    j_kv_money(o, "cg_prop_indexed_tax", r.cg_prop_choice_idx_tax);
    j_kv_str(o, "cg_prop_best_mode", r.cg_prop_best_mode);
    j_kv_money(o, "cg_prop_savings", r.cg_prop_savings);
    j_kv_money(o, "cg_vda_115bbh", r.cg_vda_115bbh);
    j_kv_money(o, "cg_stcl_cf_out", r.cg_stcl_cf_out);
    j_kv_money(o, "cg_ltcl_cf_out", r.cg_ltcl_cf_out);
    j_kv_money(o, "os_normal", r.os_normal);
    j_kv_money(o, "dividends", r.dividends);
    j_kv_money(o, "family_pension_deduction", r.family_pension_ded);
    j_kv_money(o, "os_winnings_115bb", r.os_winnings_115bb);
    j_kv_money(o, "os_online_games_115bbj", r.os_online_games_115bbj);
    j_kv_money(o, "gti_normal", r.gti_normal);
    j_kv_money(o, "gross_total_income", r.gti_total);
    // Deduction breakdown
    o += "\"deductions_breakdown\":{";
    j_kv_money(o, "80C", r.ded_80c);
    j_kv_money(o, "80CCD_1B", r.ded_80ccd1b);
    j_kv_money(o, "80CCD_2", r.ded_80ccd2);
    j_kv_money(o, "80D", r.ded_80d);
    j_kv_money(o, "80E", r.ded_80e);
    j_kv_money(o, "80EEB", r.ded_80eeb);
    j_kv_money(o, "80G", r.ded_80g);
    j_kv_money(o, "80GG", r.ded_80gg);
    j_kv_money(o, "80TTA_TTB", r.ded_80tta_ttb);
    j_kv_money(o, "80U_DD", r.ded_80u_dd);
    j_kv_money(o, "80DDB", r.ded_80ddb, false);
    o += "},";
    j_kv_money(o, "chapter_via_deductions", r.chapter_via_total);
    j_kv_money(o, "total_income_before_rounding", r.ti_before_round);
    j_kv_money(o, "total_income_rounded", r.ti_rounded);
    j_kv_money(o, "total_income_normal", r.ti_normal);
    j_kv_money(o, "basic_exemption_shifted", r.basic_exemp_shifted);
    j_kv_money(o, "slab_tax", r.slab_tax);
    j_kv_money(o, "tax_111a", r.tax_111a);
    j_kv_money(o, "tax_112a", r.tax_112a);
    j_kv_money(o, "tax_112", r.tax_112);
    j_kv_money(o, "tax_vda_115bbh", r.tax_vda);
    j_kv_money(o, "tax_115bb", r.tax_115bb);
    j_kv_money(o, "tax_115bbj", r.tax_115bbj);
    j_kv_money(o, "special_rate_tax", r.special_rate_tax);
    j_kv_money(o, "rebate_87a", r.rebate_87a);
    j_kv_money(o, "marginal_relief_87a", r.marginal_relief_87a);
    j_kv_money(o, "tax_after_rebate", r.tax_after_rebate);
    j_kv_money(o, "surcharge_before_relief", r.surcharge_before_relief);
    j_kv_money(o, "marginal_relief_surcharge", r.marginal_relief_surcharge);
    j_kv_money(o, "surcharge", r.surcharge);
    j_kv_int(o, "surcharge_bracket_bps", r.surcharge_bracket_bps);
    j_kv_money(o, "cess", r.cess);
    j_kv_money(o, "total_tax_before_round", r.total_tax_before_round);
    j_kv_money(o, "relief_89_1", r.relief_89_1);
    j_kv_money(o, "ftc_form67", r.ftc_form67);
    j_kv_money(o, "buyback_as_dividend", r.buyback_as_dividend);
    j_kv_money(o, "buyback_as_cg_gain", r.buyback_as_cg_gain);
    j_kv_money(o, "total_tax", r.total_tax);
    j_kv_money(o, "interest_234a", r.interest_234a);
    j_kv_money(o, "interest_234b", r.interest_234b);
    j_kv_money(o, "interest_234c", r.interest_234c);
    j_kv_money(o, "fee_234f", r.fee_234f);
    j_kv_money(o, "refund_interest_244a", r.refund_interest_244a);
    j_kv_money(o, "total_payable_with_interest", r.total_payable_with_interest);
    j_kv_money(o, "taxes_paid", r.taxes_paid);
    j_kv_money(o, "net_tax_payable", r.net_tax_payable);
    j_kv_money(o, "refund_due", r.refund_due);
    j_kv_int(o, "effective_rate_bps", r.effective_rate_bps);
    j_kv_bool(o, "agri_integrated", r.agri_integrated);
    j_kv_bool(o, "bfla_blocked_belated", r.bfla_blocked_belated);
    j_kv_bool(o, "audit_44ab_required", r.audit_44ab_required);
    j_kv_bool(o, "form_10iea_required", r.form_10iea_required);
    o += "\"workings\":[";
    for (size_t i = 0; i < r.workings.size(); i++) {
        if (i > 0) o.push_back(',');
        const auto& w = r.workings[i];
        o.push_back('{');
        j_kv_str(o, "step", "W-" + std::to_string(i + 1));
        j_kv_str(o, "section_1961", w.section_1961);
        j_kv_str(o, "section_2025", w.section_2025);
        j_kv_str(o, "label", w.label);
        j_kv_money(o, "amount", w.amount, false);
        o.push_back('}');
    }
    o += "]}";
}

static std::string serialize_output(const EngineOutput& out, const Params& p) {
    std::string o;
    o.reserve(4096);
    if (!out.ok) {
        o.push_back('{');
        j_kv_bool(o, "ok", false);
        j_kv_str(o, "status", "INPUT_REJECTED");
        j_kv_str(o, "error_code", out.error_code);
        j_kv_str(o, "error_message", out.error_msg, false);
        o.push_back('}');
        return o;
    }
    o.push_back('{');
    j_kv_bool(o, "ok", true);
    j_kv_str(o, "engine", "autoca_cpp20_int128");
    j_kv_str(o, "act", p.act);
    j_kv_str(o, "period", p.period);
    j_kv_str(o, "assessment_year", p.ay);
    j_kv_str(o, "status", "CALCULATED_UNAPPROVED");
    j_kv_str(o, "disclaimer", "DRAFT - not reviewed by a CA - not for filing");
    o += "\"claims\":{\"approved\":false,\"filing_ready\":false,\"ca_reviewed\":false,\"production_ready\":false,\"independent_ca_approved\":false,\"official_utility_verified\":false},";
    j_kv_str(o, "residency", out.residency);
    j_kv_str(o, "age_category", out.age_cat);
    j_kv_str(o, "filing_type", out.filing_type);
    j_kv_str(o, "filing_date", out.filing_date);
    j_kv_str(o, "due_date", out.due_date);
    j_kv_str(o, "belated_deadline", p.belated_deadline);
    j_kv_str(o, "revised_deadline", p.revised_deadline);
    j_kv_bool(o, "is_belated", out.is_belated);
    j_kv_str(o, "filing_window_status", out.filing_window_status);
    j_kv_str(o, "itr_form", out.itr_form);
    o += "\"itr_reasons\":[";
    for (size_t i = 0; i < out.itr_reasons.size(); i++) {
        if (i > 0) o.push_back(',');
        j_str(o, out.itr_reasons[i]);
    }
    o += "],\"comparison\":{";
    if (out.recommendation_suppressed) {
        o += "\"cheaper_regime\":null,\"difference_rupees\":null,";
    } else {
        j_kv_str(o, "cheaper_regime", out.cheaper_regime);
        j_kv_money(o, "difference_rupees", out.savings_rupees);
    }
    j_kv_bool(o, "recommendation_suppressed", out.recommendation_suppressed);
    if (out.suppression_reason.empty()) o += "\"suppression_reason\":null";
    else j_kv_str(o, "suppression_reason", out.suppression_reason, false);
    o += "},\"by_regime\":{";
    o += "\"NEW\":";
    if (out.has_new) write_regime_json(o, out.r_new); else o += "null";
    o += ",\"OLD\":";
    if (out.has_old) write_regime_json(o, out.r_old); else o += "null";
    o += "},\"warnings\":[";
    for (size_t i = 0; i < out.warnings.size(); i++) {
        if (i > 0) o.push_back(',');
        j_str(o, out.warnings[i]);
    }
    o += "],\"open_questions\":[";
    for (size_t i = 0; i < out.open_questions.size(); i++) {
        if (i > 0) o.push_back(',');
        j_str(o, out.open_questions[i]);
    }
    o += "],\"ca_escalation_reasons\":[";
    for (size_t i = 0; i < out.ca_escalation_reasons.size(); i++) {
        if (i > 0) o.push_back(',');
        j_str(o, out.ca_escalation_reasons[i]);
    }
    o += "],";
    j_kv_int(o, "engine_compute_us", out.compute_us, false);
    o.push_back('}');
    return o;
}

} // namespace autoca

int main(int argc, char** argv) {
    std::ios::sync_with_stdio(false);
    std::cin.tie(nullptr);

    std::string params_path = "params_fy2526.json";
    bool daemon = false;
    int64_t bench_n = 0;
    for (int i = 1; i < argc; i++) {
        std::string a = argv[i];
        if (a == "--params" && i + 1 < argc) params_path = argv[++i];
        else if (a == "--daemon") daemon = true;
        else if (a == "--bench" && i + 1 < argc) bench_n = std::stoll(argv[++i]);
    }

    autoca::Params params;
    std::string err;
    if (!autoca::load_params_file(params_path, params, err)) {
        std::string out = "{\"ok\":false,\"status\":\"PARAMS_ERROR\",\"error_message\":";
        autoca::j_str(out, err);
        out += "}\n";
        std::cout << out << std::flush;
        return 2;
    }

    if (bench_n > 0) {
        std::stringstream ss;
        ss << std::cin.rdbuf();
        std::string line = ss.str();
        autoca::JsonVal req;
        autoca::JsonParser jp(line);
        if (!jp.parse(req, err)) {
            std::cerr << "Bench input parse error: " << err << "\n";
            return 3;
        }
        auto t0 = std::chrono::steady_clock::now();
        volatile size_t sink = 0;
        for (int64_t i = 0; i < bench_n; i++) {
            auto r = autoca::compute_request(req, params);
            sink = sink + static_cast<size_t>(r.r_new.total_tax & 0xFF);
        }
        auto t1 = std::chrono::steady_clock::now();
        auto total_us = std::chrono::duration_cast<std::chrono::microseconds>(t1 - t0).count();
        std::string out = "{\"ok\":true,\"iterations\":" + std::to_string(bench_n) +
                          ",\"total_us\":" + std::to_string(total_us) +
                          ",\"avg_us\":" + std::to_string(bench_n > 0 ? total_us / bench_n : 0) +
                          ",\"status\":\"NOT_REPRESENTATIVE\"}\n";
        std::cout << out << std::flush;
        return 0;
    }

    if (daemon) {
        std::string line;
        while (std::getline(std::cin, line)) {
            if (line.empty()) continue;
            if (line == "{\"op\":\"PING\"}") {
                std::cout << "{\"ok\":true,\"op\":\"PONG\",\"engine\":\"autoca_cpp20_int128\",\"period\":";
                std::string pjson; autoca::j_str(pjson, params.period);
                std::cout << pjson << "}\n" << std::flush;
                continue;
            }
            if (line == "{\"op\":\"QUIT\"}") {
                std::cout << "{\"ok\":true,\"op\":\"BYE\"}\n" << std::flush;
                break;
            }
            autoca::JsonVal req;
            std::string perr;
            autoca::JsonParser jp(line);
            if (!jp.parse(req, perr)) {
                autoca::EngineOutput bad;
                bad.error_code = "INPUT_BAD_JSON";
                bad.error_msg = perr;
                std::cout << autoca::serialize_output(bad, params) << '\n' << std::flush;
                continue;
            }
            auto res = autoca::compute_request(req, params);
            std::cout << autoca::serialize_output(res, params) << '\n' << std::flush;
        }
        return 0;
    }

    std::stringstream ss;
    ss << std::cin.rdbuf();
    std::string raw_in = ss.str();
    autoca::JsonVal req;
    autoca::JsonParser jp(raw_in);
    if (!jp.parse(req, err)) {
        autoca::EngineOutput bad;
        bad.error_code = "INPUT_BAD_JSON";
        bad.error_msg = err;
        std::cout << autoca::serialize_output(bad, params) << '\n';
        return 1;
    }
    auto res = autoca::compute_request(req, params);
    std::cout << autoca::serialize_output(res, params) << '\n';
    return res.ok ? 0 : 1;
}
