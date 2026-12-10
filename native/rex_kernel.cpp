// Native best-first search kernel for gorith-rex.
//
// This is an accelerator, not a second source of truth. It mirrors the Python
// `optimize_best_first` strategy for the selected registered built-in rules
// and a flat cost profile (one price per selected rewrite rule and one per
// primitive-operation kind). The default catalogue remains ten rules; ABI v2
// accepts any ordered subset of the fourteen registered IDs. It returns a
// derivation as (selected-rule index, application index, path) steps; Python
// replays those steps through the typed rules and refuses any disagreement.
//
// Mirrored sources (read them side by side):
//   domain.py, expression.py      syntax, values, node counts, preorder paths
//   rules/*.py                    candidates, in catalogue order
//   rules/api.py                  applications_for: walk x rules x candidates
//   costs.py                      expression_cost: operation counts per node
//   best_first.py                 queue order, dominance, limits, stop reasons
//
// Costs are integers scaled by a power of ten chosen by the caller, so every sum
// is exact and ties are decided exactly as Python's Decimal sums decide them.
#include <algorithm>
#include <cstdint>
#include <cstring>
#include <functional>
#include <memory>
#include <map>
#include <limits>
#include <string>
#include <unordered_set>
#include <new>
#include <queue>
#include <unordered_map>
#include <vector>
#include "rex_kernel.h"

namespace {

using i64 = std::int64_t;
using i32 = std::int32_t;

struct Overflow {};
struct Invalid {};
struct Unsupported {};

inline i64 add_checked(i64 a, i64 b) { i64 r; if (__builtin_add_overflow(a, b, &r)) throw Overflow{}; return r; }
inline i64 sub_checked(i64 a, i64 b) { i64 r; if (__builtin_sub_overflow(a, b, &r)) throw Overflow{}; return r; }
inline i64 mul_checked(i64 a, i64 b) { i64 r; if (__builtin_mul_overflow(a, b, &r)) throw Overflow{}; return r; }

inline i64 pow_checked(i64 base, i64 exponent) {
  i64 result = 1;
  for (i64 i = 0; i < exponent; ++i) result = mul_checked(result, base);
  return result;
}

enum Kind : i64 { LIT = 1, DOT, VSUM, SUM, DIFF, PROD, QUO, POW, VEC, SHIFT, TRI };
enum Price : int { P_ADD = 0, P_SUB, P_MUL, P_DIV, P_POW, P_COUNT };
constexpr int kMaxAxes = REX_KERNEL_MAX_AXES;
constexpr int kMaxSteps = REX_KERNEL_MAX_STEPS;
constexpr int kMaxPath = REX_KERNEL_MAX_PATH;
constexpr int kMaxRules = REX_KERNEL_MAX_RULES;
constexpr int kMaxExpressionNodes = REX_KERNEL_MAX_EXPRESSION_NODES;
constexpr int64_t kMaxApplications = REX_KERNEL_MAX_APPLICATIONS;
constexpr int kMaxPriceDecimals = REX_KERNEL_MAX_PRICE_DECIMALS;

struct Info {
  i64 value = 0;
  i32 nodes = 0;
  i32 counts[P_COUNT] = {0, 0, 0, 0, 0};
};

struct VecView {
  const i64* comps = nullptr;  // (axis, base value) pairs
  i32 k = 0;
  i64 offset = 0;
  bool shifted = false;
  i32 base = 0;
  i64 axis(int i) const { return comps[2 * i]; }
  i64 base_value(int i) const { return comps[2 * i + 1]; }
  i64 eff(int i) const { return add_checked(comps[2 * i + 1], offset); }
};

// Hash-consed store of expressions and vectors: equal syntax has equal ids.
class Store {
 public:
  i32 literal(i64 v) {
    i64 key[2] = {LIT, v};
    bool created;
    i32 id = intern(key, 2, created);
    if (created) { Info in; in.value = v; in.nodes = 1; info_[id] = in; }
    return id;
  }

  i32 triangular(i64 index) {
    if (index < 0) throw Invalid{};
    i64 key[2] = {TRI, index};
    bool created;
    i32 id = intern(key, 2, created);
    if (created) {
      i64 next = add_checked(index, 1);
      i64 left = index, right = next;
      if ((left & 1) == 0) left /= 2; else right /= 2;
      Info in;
      in.value = mul_checked(left, right);
      in.nodes = 1;
      info_[id] = in;
    }
    return id;
  }

  i32 vector(const std::vector<std::pair<i64, i64>>& comps) {
    if (comps.empty()) throw Invalid{};
    if (comps.size() > static_cast<size_t>(kMaxAxes)) throw Unsupported{};
    scratch_.assign(2, 0);
    scratch_[0] = VEC;
    scratch_[1] = static_cast<i64>(comps.size());
    for (const auto& c : comps) { scratch_.push_back(c.first); scratch_.push_back(c.second); }
    for (size_t i = 0; i < comps.size(); ++i)
      for (size_t j = i + 1; j < comps.size(); ++j)
        if (comps[i].first == comps[j].first) throw Invalid{};
    bool created;
    i32 id = intern(scratch_.data(), static_cast<i32>(scratch_.size()), created);
    return id;
  }

  i32 shifted(i32 base, i64 offset) {
    if (kind(base) != VEC) throw Invalid{};
    i64 key[3] = {SHIFT, base, offset};
    bool created;
    return intern(key, 3, created);
  }

  VecView view(i32 id) const {
    const i64* k = key(id);
    VecView v;
    if (k[0] == VEC) {
      v.comps = k + 2; v.k = static_cast<i32>(k[1]); v.offset = 0; v.shifted = false; v.base = id;
    } else if (k[0] == SHIFT) {
      i32 b = static_cast<i32>(k[1]);
      const i64* bk = key(b);
      v.comps = bk + 2; v.k = static_cast<i32>(bk[1]); v.offset = k[2]; v.shifted = true; v.base = b;
    } else {
      throw Invalid{};
    }
    return v;
  }

  // Vector.with_value / ShiftedVector.with_value: change one effective component.
  i32 with_value(i32 vid, i64 axis, i64 value) {
    VecView v = view(vid);
    std::vector<std::pair<i64, i64>> comps;
    comps.reserve(v.k);
    bool found = false;
    for (int i = 0; i < v.k; ++i) {
      if (v.axis(i) == axis) { comps.emplace_back(axis, sub_checked(value, v.offset)); found = true; }
      else comps.emplace_back(v.axis(i), v.base_value(i));
    }
    if (!found) throw Invalid{};
    i32 base = vector(comps);
    return v.shifted ? shifted(base, v.offset) : base;
  }

  // Vector.select / ShiftedVector.select: a block in the requested axis order.
  i32 select(i32 vid, const i64* axes, int n) {
    VecView v = view(vid);
    std::vector<std::pair<i64, i64>> comps;
    comps.reserve(n);
    for (int a = 0; a < n; ++a) {
      int idx = -1;
      for (int i = 0; i < v.k; ++i) if (v.axis(i) == axes[a]) { idx = i; break; }
      if (idx < 0) throw Invalid{};
      comps.emplace_back(axes[a], v.base_value(idx));
    }
    i32 base = vector(comps);
    return v.shifted ? shifted(base, v.offset) : base;
  }

  i32 dot(i32 left, i32 right) {
    i64 key[3] = {DOT, left, right};
    bool created;
    i32 id = intern(key, 3, created);
    if (created) {
      VecView l = view(left), r = view(right);
      if (l.k != r.k) throw Invalid{};
      i64 value = 0;
      for (int i = 0; i < l.k; ++i) {
        int j = -1;
        for (int t = 0; t < r.k; ++t) if (r.axis(t) == l.axis(i)) { j = t; break; }
        if (j < 0) throw Invalid{};
        value = add_checked(value, mul_checked(l.eff(i), r.eff(j)));
      }
      Info in;
      in.value = value;
      in.nodes = 1 + vnodes(l) + vnodes(r);
      in.counts[P_MUL] = l.k;
      in.counts[P_ADD] = (l.k - 1) + (l.shifted && l.offset != 0 ? l.k : 0) + (r.shifted && r.offset != 0 ? r.k : 0);
      info_[id] = in;
    }
    return id;
  }

  i32 vector_sum(i32 vec) {
    i64 key[2] = {VSUM, vec};
    bool created;
    i32 id = intern(key, 2, created);
    if (created) {
      VecView v = view(vec);
      i64 value = 0;
      for (int i = 0; i < v.k; ++i) value = add_checked(value, v.eff(i));
      Info in;
      in.value = value;
      in.nodes = 1 + vnodes(v);
      in.counts[P_ADD] = (v.k - 1) + (v.shifted && v.offset != 0 ? v.k : 0);
      info_[id] = in;
    }
    return id;
  }

  i32 sum(const std::vector<i32>& terms) {
    if (terms.size() < 2) throw Invalid{};
    if (terms.size() > static_cast<size_t>(kMaxAxes)) throw Unsupported{};
    scratch_.assign(2, 0);
    scratch_[0] = SUM;
    scratch_[1] = static_cast<i64>(terms.size());
    for (i32 t : terms) scratch_.push_back(t);
    bool created;
    i32 id = intern(scratch_.data(), static_cast<i32>(scratch_.size()), created);
    if (created) {
      Info in;
      in.nodes = 1;
      for (i32 t : terms) {
        const Info& c = info_[t];
        in.value = add_checked(in.value, c.value);
        in.nodes += c.nodes;
        for (int p = 0; p < P_COUNT; ++p) in.counts[p] += c.counts[p];
      }
      in.counts[P_ADD] += static_cast<i32>(terms.size()) - 1;
      info_[id] = in;
    }
    return id;
  }

  // make_sum: no node for a single term.
  i32 make_sum(const std::vector<i32>& terms) {
    if (terms.empty()) return literal(0);
    if (terms.size() == 1) return terms[0];
    return sum(terms);
  }

  i32 binary(Kind kd, i32 a, i32 b) {
    i64 key[3] = {kd, a, b};
    bool created;
    i32 id = intern(key, 3, created);
    if (created) {
      const Info& x = info_[a];
      const Info& y = info_[b];
      Info in;
      in.nodes = 1 + x.nodes + y.nodes;
      for (int p = 0; p < P_COUNT; ++p) in.counts[p] = x.counts[p] + y.counts[p];
      switch (kd) {
        case DIFF: in.value = sub_checked(x.value, y.value); in.counts[P_SUB] += 1; break;
        case PROD: in.value = mul_checked(x.value, y.value); in.counts[P_MUL] += 1; break;
        case QUO:
          if (y.value == 0 || x.value % y.value != 0) throw Invalid{};
          in.value = x.value / y.value; in.counts[P_DIV] += 1; break;
        default: throw Invalid{};
      }
      info_[id] = in;
    }
    return id;
  }
  i32 product(i32 a, i32 b) { return binary(PROD, a, b); }
  i32 difference(i32 a, i32 b) { return binary(DIFF, a, b); }
  i32 quotient(i32 a, i32 b) { return binary(QUO, a, b); }

  i32 power(i32 base, i64 exponent) {
    if (exponent < 0) throw Invalid{};
    i64 key[3] = {POW, base, exponent};
    bool created;
    i32 id = intern(key, 3, created);
    if (created) {
      const Info& x = info_[base];
      if (exponent == 0 && x.value == 0) throw Invalid{};
      Info in;
      in.value = pow_checked(x.value, exponent);
      in.nodes = 1 + x.nodes;
      for (int p = 0; p < P_COUNT; ++p) in.counts[p] = x.counts[p];
      in.counts[P_POW] += 1;
      info_[id] = in;
    }
    return id;
  }

  i64 kind(i32 id) const { return key(id)[0]; }
  const Info& info(i32 id) const { return info_[id]; }
  const i64* key(i32 id) const { return entries_[id].ptr; }

  // Scalar-expression children, in the order of expression.children().
  int children(i32 id, i32* out) const {
    const i64* k = key(id);
    switch (k[0]) {
      case SUM: { int n = static_cast<int>(k[1]); for (int i = 0; i < n; ++i) out[i] = static_cast<i32>(k[2 + i]); return n; }
      case DIFF: case PROD: case QUO: out[0] = static_cast<i32>(k[1]); out[1] = static_cast<i32>(k[2]); return 2;
      case POW: out[0] = static_cast<i32>(k[1]); return 1;
      default: return 0;
    }
  }

  // replace_at_path (copy-on-write), rebuilding ancestors through the interner.
  i32 replace(i32 root, const i32* path, int len, i32 replacement) {
    if (len == 0) return replacement;
    const i64* k = key(root);
    int index = path[0];
    switch (k[0]) {
      case SUM: {
        int n = static_cast<int>(k[1]);
        if (index >= n) throw Invalid{};
        std::vector<i32> terms(n);
        for (int i = 0; i < n; ++i) terms[i] = static_cast<i32>(k[2 + i]);
        terms[index] = replace(terms[index], path + 1, len - 1, replacement);
        return sum(terms);
      }
      case DIFF: case PROD: case QUO: {
        if (index >= 2) throw Invalid{};
        i32 a = static_cast<i32>(k[1]), b = static_cast<i32>(k[2]);
        if (index == 0) a = replace(a, path + 1, len - 1, replacement);
        else b = replace(b, path + 1, len - 1, replacement);
        return binary(static_cast<Kind>(k[0]), a, b);
      }
      case POW: {
        if (index != 0) throw Invalid{};
        i32 base = replace(static_cast<i32>(k[1]), path + 1, len - 1, replacement);
        return power(base, k[2]);
      }
      default: throw Invalid{};
    }
  }

  size_t size() const { return entries_.size(); }

 private:
  // Keys live in a chunked arena, so a pointer or VecView taken from key() stays valid while the
  // interner grows.  A relocating vector here let rules read freed memory after interning.
  struct Entry { const i64* ptr; i32 len; i32 next; };

  const i64* store_key(const i64* key, i32 len) {
    if (static_cast<size_t>(len) > chunk_capacity_ - chunk_used_) {
      chunk_capacity_ = std::max<size_t>(kChunkWords, static_cast<size_t>(len));
      chunks_.push_back(std::make_unique<i64[]>(chunk_capacity_));
      chunk_used_ = 0;
    }
    i64* destination = chunks_.back().get() + chunk_used_;
    std::memcpy(destination, key, sizeof(i64) * len);
    chunk_used_ += static_cast<size_t>(len);
    return destination;
  }

  static constexpr size_t kChunkWords = 1 << 16;

  static i32 vnodes(const VecView& v) { return 1 + (v.shifted ? 1 : 0) + v.k; }

  static uint64_t mix(uint64_t h, uint64_t x) {
    h ^= x + 0x9e3779b97f4a7c15ULL + (h << 6) + (h >> 2);
    h *= 0xff51afd7ed558ccdULL;
    h ^= h >> 33;
    return h;
  }

  i32 intern(const i64* key, i32 len, bool& created) {
    uint64_t h = 0x84222325cbf29ce4ULL;
    for (i32 i = 0; i < len; ++i) h = mix(h, static_cast<uint64_t>(key[i]));
    auto found = heads_.find(h);
    i32 cursor = found == heads_.end() ? -1 : found->second;
    while (cursor >= 0) {
      const Entry& e = entries_[cursor];
      if (e.len == len && std::memcmp(e.ptr, key, sizeof(i64) * len) == 0) {
        created = false;
        return cursor;
      }
      cursor = e.next;
    }
    if (entries_.size() >= static_cast<size_t>(kMaxExpressionNodes)) throw Unsupported{};
    i32 id = static_cast<i32>(entries_.size());
    Entry e;
    e.ptr = store_key(key, len);
    e.len = len;
    e.next = found == heads_.end() ? -1 : found->second;
    entries_.push_back(e);
    info_.emplace_back();
    heads_[h] = id;
    created = true;
    return id;
  }

  std::vector<std::unique_ptr<i64[]>> chunks_;
  size_t chunk_capacity_ = 0;
  size_t chunk_used_ = 0;
  std::vector<Entry> entries_;
  std::vector<Info> info_;
  std::unordered_map<uint64_t, i32> heads_;
  std::vector<i64> scratch_;
};

struct Pairs {
  int n = 0;
  i64 axis[kMaxAxes];
  i64 l[kMaxAxes];
  i64 r[kMaxAxes];
};

// DotProduct.axis_pairs: paired factors in left-vector presentation order.
void axis_pairs(const Store& s, i32 dot_id, Pairs& out) {
  const i64* k = s.key(dot_id);
  VecView l = s.view(static_cast<i32>(k[1])), r = s.view(static_cast<i32>(k[2]));
  if (l.k > kMaxAxes) throw Unsupported{};
  out.n = l.k;
  for (int i = 0; i < l.k; ++i) {
    int j = -1;
    for (int t = 0; t < r.k; ++t) if (r.axis(t) == l.axis(i)) { j = t; break; }
    if (j < 0) throw Invalid{};
    out.axis[i] = l.axis(i);
    out.l[i] = l.eff(i);
    out.r[i] = r.eff(j);
  }
}

i64 gcd_all(const i64* values, int n) {
  i64 g = 0;
  for (int i = 0; i < n; ++i) {
    i64 a = g, b = values[i];
    if (a < 0) a = -a;
    if (b < 0) b = -b;
    while (b) { i64 t = a % b; a = b; b = t; }
    g = a;
  }
  return g;
}

// True when `id` is Product(IntegerLiteral, IntegerLiteral); sets the two values.
bool literal_product(const Store& s, i32 id, i64& left, i64& right) {
  const i64* k = s.key(id);
  if (k[0] != PROD) return false;
  i32 a = static_cast<i32>(k[1]), b = static_cast<i32>(k[2]);
  if (s.kind(a) != LIT || s.kind(b) != LIT) return false;
  left = s.key(a)[1];
  right = s.key(b)[1];
  return true;
}

// Rules/_positive_integer_products and its siblings: every term a positive literal product.
bool positive_products(const Store& s, const i64* terms, int n, std::vector<std::pair<i64, i64>>& pairs) {
  pairs.clear();
  for (int i = 0; i < n; ++i) {
    i64 w, c;
    if (!literal_product(s, static_cast<i32>(terms[i]), w, c) || w <= 0 || c <= 0) return false;
    pairs.emplace_back(w, c);
  }
  return true;
}

using Out = std::vector<i32>;

void rule_gcd(Store& s, i32 id, Out& out) {  // rules/gcd.py
  const i64* k = s.key(id);
  if (k[0] == DOT) {
    VecView lv = s.view(static_cast<i32>(k[1])), rv = s.view(static_cast<i32>(k[2]));
    if (lv.shifted || rv.shifted) return;
    Pairs p;
    axis_pairs(s, id, p);
    i64 left_values[kMaxAxes], right_values[kMaxAxes];
    for (int i = 0; i < lv.k; ++i) left_values[i] = lv.base_value(i);
    for (int i = 0; i < p.n; ++i) right_values[i] = p.r[i];
    for (int i = 0; i < lv.k; ++i) if (left_values[i] <= 0) return;
    for (int i = 0; i < p.n; ++i) if (right_values[i] <= 0) return;
    i64 lg = gcd_all(left_values, lv.k), rg = gcd_all(right_values, p.n);
    if (lg == 1 && rg == 1) return;
    std::vector<std::pair<i64, i64>> lc, rc;
    for (int i = 0; i < lv.k; ++i) lc.emplace_back(lv.axis(i), lv.base_value(i) / lg);
    for (int i = 0; i < rv.k; ++i) rc.emplace_back(rv.axis(i), rv.base_value(i) / rg);
    i32 reduced = s.dot(s.vector(lc), s.vector(rc));
    out.push_back(s.product(s.literal(mul_checked(lg, rg)), reduced));
    return;
  }
  if (k[0] != SUM) return;
  std::vector<std::pair<i64, i64>> pairs;
  if (!positive_products(s, k + 2, static_cast<int>(k[1]), pairs)) return;
  std::vector<i64> ws, cs;
  for (auto& pr : pairs) { ws.push_back(pr.first); cs.push_back(pr.second); }
  i64 wg = gcd_all(ws.data(), static_cast<int>(ws.size())), cg = gcd_all(cs.data(), static_cast<int>(cs.size()));
  if (wg == 1 && cg == 1) return;
  std::vector<i32> reduced;
  for (auto& pr : pairs) reduced.push_back(s.product(s.literal(pr.first / wg), s.literal(pr.second / cg)));
  i32 inner = s.sum(reduced);
  out.push_back(s.product(s.literal(mul_checked(wg, cg)), inner));
}

void rule_transpose(Store& s, i32 id, Out& out) {  // rules/transposition.py
  const i64* k = s.key(id);
  if (k[0] == PROD) {
    i32 a = static_cast<i32>(k[1]), b = static_cast<i32>(k[2]);
    if (a == b) return;
    out.push_back(s.product(b, a));
    return;
  }
  if (k[0] != DOT) return;
  i32 lvec = static_cast<i32>(k[1]), rvec = static_cast<i32>(k[2]);
  Pairs p;
  axis_pairs(s, id, p);
  for (int i = 0; i < p.n; ++i) {
    if (p.l[i] == p.r[i]) continue;
    i32 nl = s.with_value(lvec, p.axis[i], p.r[i]);
    i32 nr = s.with_value(rvec, p.axis[i], p.l[i]);
    out.push_back(s.dot(nl, nr));
  }
}

void rule_coalesce(Store& s, i32 id, Out& out) {  // rules/coalesce.py
  const i64* k = s.key(id);
  if (k[0] == DOT) {
    i32 lvec = static_cast<i32>(k[1]), rvec = static_cast<i32>(k[2]);
    Pairs p;
    axis_pairs(s, id, p);
    // Groups by coefficient in order of first appearance.
    i64 group_value[kMaxAxes];
    int group_count = 0;
    int group_of[kMaxAxes];
    for (int i = 0; i < p.n; ++i) {
      int g = -1;
      for (int t = 0; t < group_count; ++t) if (group_value[t] == p.r[i]) { g = t; break; }
      if (g < 0) { g = group_count++; group_value[g] = p.r[i]; }
      group_of[i] = g;
    }
    for (int g = 0; g < group_count; ++g) {
      i64 grouped[kMaxAxes], remaining[kMaxAxes];
      int gn = 0, rn = 0;
      for (int i = 0; i < p.n; ++i) {
        if (group_of[i] == g) grouped[gn++] = p.axis[i]; else remaining[rn++] = p.axis[i];
      }
      if (gn < 2) continue;
      i32 grouped_expr = s.product(s.literal(group_value[g]), s.vector_sum(s.select(lvec, grouped, gn)));
      if (rn > 0) {
        i32 residual = s.dot(s.select(lvec, remaining, rn), s.select(rvec, remaining, rn));
        out.push_back(s.sum({grouped_expr, residual}));
      } else {
        out.push_back(grouped_expr);
      }
    }
    return;
  }
  if (k[0] != SUM) return;
  int n = static_cast<int>(k[1]);
  std::vector<std::pair<i64, i64>> pairs;
  for (int i = 0; i < n; ++i) {
    i64 w, c;
    if (!literal_product(s, static_cast<i32>(k[2 + i]), w, c)) return;
    pairs.emplace_back(w, c);
  }
  std::vector<i64> coefficients;
  for (auto& pr : pairs) coefficients.push_back(pr.second);
  std::sort(coefficients.begin(), coefficients.end());
  coefficients.erase(std::unique(coefficients.begin(), coefficients.end()), coefficients.end());
  for (i64 coefficient : coefficients) {
    std::vector<int> matched;
    for (int i = 0; i < n; ++i) if (pairs[i].second == coefficient) matched.push_back(i);
    if (matched.size() < 2) continue;
    std::vector<i32> weights;
    for (int i : matched) weights.push_back(s.literal(pairs[i].first));
    i32 combined = s.product(s.sum(weights), s.literal(coefficient));
    std::vector<i32> output;
    for (int i = 0; i < n; ++i) {
      if (i == matched[0]) output.push_back(combined);
      else if (pairs[i].second != coefficient) output.push_back(static_cast<i32>(k[2 + i]));
    }
    out.push_back(s.make_sum(output));
  }
}

void rule_baseline(Store& s, i32 id, Out& out) {  // rules/baseline.py
  const i64* k = s.key(id);
  if (k[0] == DOT) {
    i32 lvec = static_cast<i32>(k[1]);
    VecView rv = s.view(static_cast<i32>(k[2]));
    Pairs p;
    axis_pairs(s, id, p);
    for (int i = 0; i < p.n; ++i) if (p.l[i] <= 0 || p.r[i] <= 0) return;
    i64 baseline = p.r[0];
    for (int i = 1; i < p.n; ++i) baseline = std::min(baseline, p.r[i]);
    i32 common = s.product(s.literal(baseline), s.vector_sum(lvec));
    i32 residual_vec;
    i64 residual_values_zero = 1;
    if (rv.shifted) {
      i64 residual_offset = sub_checked(rv.offset, baseline);
      residual_vec = residual_offset == 0 ? rv.base : s.shifted(rv.base, residual_offset);
      VecView res = s.view(residual_vec);
      for (int i = 0; i < res.k; ++i) if (res.eff(i) != 0) residual_values_zero = 0;
    } else {
      std::vector<std::pair<i64, i64>> comps;
      for (int i = 0; i < rv.k; ++i) comps.emplace_back(rv.axis(i), sub_checked(rv.base_value(i), baseline));
      residual_vec = s.vector(comps);
      for (auto& c : comps) if (c.second != 0) residual_values_zero = 0;
    }
    if (residual_values_zero) { out.push_back(common); return; }
    i32 residual = s.dot(lvec, residual_vec);
    out.push_back(s.make_sum({common, residual}));
    return;
  }
  if (k[0] != SUM) return;
  std::vector<std::pair<i64, i64>> pairs;
  if (!positive_products(s, k + 2, static_cast<int>(k[1]), pairs)) return;
  i64 baseline = pairs[0].second;
  for (auto& pr : pairs) baseline = std::min(baseline, pr.second);
  std::vector<i32> weights;
  for (auto& pr : pairs) weights.push_back(s.literal(pr.first));
  std::vector<i32> terms;
  terms.push_back(s.product(s.literal(baseline), s.make_sum(weights)));
  for (auto& pr : pairs)
    if (pr.second > baseline) terms.push_back(s.product(s.literal(pr.first), s.literal(pr.second - baseline)));
  out.push_back(s.make_sum(terms));
}

// Shared by both branches of rules/abel.py: weight differences and coefficient suffix sums.
i32 abel_replacement(Store& s, const std::vector<std::pair<i64, i64>>& pairs) {
  std::vector<i32> suffix_terms;
  for (size_t index = 0; index < pairs.size(); ++index) {
    i64 delta = index == 0 ? pairs[0].first : sub_checked(pairs[index].first, pairs[index - 1].first);
    std::vector<i32> coefficients;
    for (size_t j = index; j < pairs.size(); ++j) coefficients.push_back(s.literal(pairs[j].second));
    suffix_terms.push_back(s.product(s.literal(delta), s.make_sum(coefficients)));
  }
  return s.make_sum(suffix_terms);
}

void rule_abel(Store& s, i32 id, Out& out) {  // rules/abel.py
  const i64* k = s.key(id);
  std::vector<std::pair<i64, i64>> pairs;
  if (k[0] == DOT) {
    VecView lv = s.view(static_cast<i32>(k[1])), rv = s.view(static_cast<i32>(k[2]));
    if (lv.shifted || rv.shifted) return;
    Pairs p;
    axis_pairs(s, id, p);
    for (int i = 0; i < p.n; ++i) {
      if (p.l[i] <= 0 || p.r[i] <= 0) return;
      pairs.emplace_back(p.l[i], p.r[i]);
    }
  } else if (k[0] == SUM) {
    if (k[1] < 2) return;
    if (!positive_products(s, k + 2, static_cast<int>(k[1]), pairs)) return;
  } else {
    return;
  }
  for (size_t i = 0; i + 1 < pairs.size(); ++i) if (pairs[i].first >= pairs[i + 1].first) return;
  out.push_back(abel_replacement(s, pairs));
}

void radix_digits(i64 value, i64 base, std::vector<i64>& digits) {
  digits.clear();
  while (value) { digits.push_back(value % base); value /= base; }
}

void rule_radix(Store& s, i32 id, Out& out) {  // rules/radix.py, bases (2, 10)
  static const i64 bases[2] = {2, 10};
  const i64* k = s.key(id);
  if (k[0] == DOT) {
    i32 lvec = static_cast<i32>(k[1]);
    VecView rv = s.view(static_cast<i32>(k[2]));
    if (rv.shifted) return;
    Pairs p;
    axis_pairs(s, id, p);
    for (int i = 0; i < p.n; ++i) if (p.l[i] <= 0 || p.r[i] <= 0) return;
    for (i64 base : bases) {
      std::vector<std::vector<i64>> digits_by_axis(p.n);
      size_t max_positions = 0;
      for (int i = 0; i < p.n; ++i) {
        radix_digits(p.r[i], base, digits_by_axis[i]);
        max_positions = std::max(max_positions, digits_by_axis[i].size());
      }
      if (max_positions <= 1) continue;
      std::vector<i32> blocks;
      for (i64 position = static_cast<i64>(max_positions) - 1; position >= 0; --position) {
        std::vector<std::pair<i64, i64>> comps;
        for (int c = 0; c < rv.k; ++c) {
          int ai = -1;
          for (int i = 0; i < p.n; ++i) if (p.axis[i] == rv.axis(c)) { ai = i; break; }
          i64 digit = static_cast<size_t>(position) < digits_by_axis[ai].size() ? digits_by_axis[ai][position] : 0;
          comps.emplace_back(rv.axis(c), digit);
        }
        blocks.push_back(s.product(s.literal(pow_checked(base, position)), s.dot(lvec, s.vector(comps))));
      }
      out.push_back(s.make_sum(blocks));
    }
    return;
  }
  if (k[0] != SUM) return;
  std::vector<std::pair<i64, i64>> pairs;
  if (!positive_products(s, k + 2, static_cast<int>(k[1]), pairs)) return;
  for (i64 base : bases) {
    std::vector<std::vector<i64>> digits(pairs.size());
    size_t max_positions = 0;
    for (size_t i = 0; i < pairs.size(); ++i) {
      radix_digits(pairs[i].second, base, digits[i]);
      max_positions = std::max(max_positions, digits[i].size());
    }
    if (max_positions <= 1) continue;
    std::vector<i32> blocks;
    for (i64 position = static_cast<i64>(max_positions) - 1; position >= 0; --position) {
      std::vector<i32> digit_terms;
      for (size_t i = 0; i < pairs.size(); ++i) {
        if (static_cast<size_t>(position) < digits[i].size() && digits[i][position] != 0)
          digit_terms.push_back(s.product(s.literal(pairs[i].first), s.literal(digits[i][position])));
      }
      if (digit_terms.empty()) continue;
      blocks.push_back(s.product(s.literal(pow_checked(base, position)), s.make_sum(digit_terms)));
    }
    out.push_back(s.make_sum(blocks));
  }
}

void rule_unit(Store& s, i32 id, Out& out) {  // rules/unit_extraction.py
  const i64* k = s.key(id);
  if (k[0] != DOT) return;
  i32 lvec = static_cast<i32>(k[1]), rvec = static_cast<i32>(k[2]);
  Pairs p;
  axis_pairs(s, id, p);
  for (int i = 0; i < p.n; ++i) {
    if (p.l[i] <= 0 || p.r[i] <= 1) continue;
    i32 residual = s.dot(lvec, s.with_value(rvec, p.axis[i], p.r[i] - 1));
    out.push_back(s.sum({s.literal(p.l[i]), residual}));
  }
}

void rule_ones(Store& s, i32 id, Out& out) {  // rules/ones.py
  const i64* k = s.key(id);
  if (k[0] != DOT) return;
  i32 lvec = static_cast<i32>(k[1]), rvec = static_cast<i32>(k[2]);
  VecView lv = s.view(lvec), rv = s.view(rvec);
  bool right_ones = true, left_ones = true;
  for (int i = 0; i < rv.k; ++i) if (rv.eff(i) != 1) right_ones = false;
  for (int i = 0; i < lv.k; ++i) if (lv.eff(i) != 1) left_ones = false;
  if (right_ones) { out.push_back(s.vector_sum(lvec)); return; }
  if (left_ones) {
    i64 axes[kMaxAxes];
    for (int i = 0; i < lv.k; ++i) axes[i] = lv.axis(i);
    out.push_back(s.vector_sum(s.select(rvec, axes, lv.k)));
  }
}

void rule_offset(Store& s, i32 id, Out& out) {  // rules/offset_distribution.py
  const i64* k = s.key(id);
  if (k[0] != DOT) return;
  i32 lvec = static_cast<i32>(k[1]), rvec = static_cast<i32>(k[2]);
  VecView lv = s.view(lvec), rv = s.view(rvec);
  if (lv.shifted && lv.offset != 0) {
    i32 a = s.dot(lv.base, rvec);
    i32 b = s.product(s.literal(lv.offset), s.vector_sum(rvec));
    out.push_back(s.make_sum({a, b}));
  }
  if (rv.shifted && rv.offset != 0) {
    i32 a = s.dot(lvec, rv.base);
    i32 b = s.product(s.literal(rv.offset), s.vector_sum(lvec));
    out.push_back(s.make_sum({a, b}));
  }
}

void rule_block(Store& s, i32 id, Out& out) {  // rules/block_split.py
  const i64* k = s.key(id);
  if (k[0] != DOT) return;
  i32 lvec = static_cast<i32>(k[1]), rvec = static_cast<i32>(k[2]);
  VecView lv = s.view(lvec);
  Pairs p;
  axis_pairs(s, id, p);
  // Contiguous runs of equal effective coefficient.
  std::vector<std::vector<int>> blocks;
  for (int i = 0; i < p.n; ++i) {
    if (blocks.empty() || p.r[blocks.back().back()] != p.r[i]) blocks.push_back({i});
    else blocks.back().push_back(i);
  }
  if (blocks.size() < 2) return;
  for (auto& b : blocks) if (b.size() < 2) return;
  const std::vector<int>& base_block = blocks[0];
  std::vector<i64> base_effective, base_values;
  for (int i : base_block) {
    base_effective.push_back(p.l[i]);
    int comp = -1;
    for (int c = 0; c < lv.k; ++c) if (lv.axis(c) == p.axis[i]) { comp = c; break; }
    base_values.push_back(lv.shifted ? lv.base_value(comp) : p.l[i]);
  }
  std::vector<i32> replacements;
  for (auto& block : blocks) {
    i64 axes[kMaxAxes];
    for (size_t j = 0; j < block.size(); ++j) axes[j] = p.axis[block[j]];
    bool has_offset = false;
    i64 offset = 0;
    if (block.size() == base_block.size()) {
      offset = sub_checked(p.l[block[0]], base_effective[0]);
      has_offset = true;
      for (size_t j = 1; j < block.size(); ++j)
        if (sub_checked(p.l[block[j]], base_effective[j]) != offset) { has_offset = false; break; }
    }
    i32 weights;
    if (!has_offset) {
      weights = s.select(lvec, axes, static_cast<int>(block.size()));
    } else {
      std::vector<std::pair<i64, i64>> comps;
      for (size_t j = 0; j < block.size(); ++j) comps.emplace_back(axes[j], base_values[j]);
      i32 block_base = s.vector(comps);
      if (lv.shifted) {
        i64 total = add_checked(lv.offset, offset);
        weights = total == 0 ? block_base : s.shifted(block_base, total);
      } else {
        weights = offset == 0 ? block_base : s.shifted(block_base, offset);
      }
    }
    replacements.push_back(s.dot(weights, s.select(rvec, axes, static_cast<int>(block.size()))));
  }
  out.push_back(s.sum(replacements));
}

uint64_t magnitude(i64 value) {
  return value < 0
      ? static_cast<uint64_t>(-(value + 1)) + 1
      : static_cast<uint64_t>(value);
}

bool checked_product(i64 left, i64 right, i64& result) {
  return !__builtin_mul_overflow(left, right, &result);
}

void rule_vector_sum_triangular(Store& s, i32 id, Out& out) {
  if (s.kind(id) != VSUM) return;
  const i64* key = s.key(id);
  VecView vector = s.view(static_cast<i32>(key[1]));
  if (vector.k < 3) return;
  int pivot = 0;
  uint64_t smallest = magnitude(vector.eff(0));
  for (int i = 1; i < vector.k; ++i) {
    const uint64_t candidate = magnitude(vector.eff(i));
    if (candidate < smallest) { smallest = candidate; pivot = i; }
  }
  const i64 scale = vector.eff(pivot);
  if (scale == 0) return;
  for (int multiplier = 1; multiplier <= vector.k; ++multiplier) {
    i64 expected;
    if (!checked_product(scale, multiplier, expected)) return;
    bool found = false;
    for (int i = 0; i < vector.k; ++i) {
      if (vector.eff(i) == expected) { found = true; break; }
    }
    if (!found) return;
  }
  i32 replacement = s.triangular(vector.k);
  if (scale != 1) replacement = s.product(s.literal(scale), replacement);
  out.push_back(replacement);
}

void rule_vector_sum_odd_square(Store& s, i32 id, Out& out) {
  if (s.kind(id) != VSUM) return;
  const i64* key = s.key(id);
  VecView vector = s.view(static_cast<i32>(key[1]));
  if (vector.k < 3) return;
  int pivot = 0;
  uint64_t smallest = magnitude(vector.eff(0));
  for (int i = 1; i < vector.k; ++i) {
    const uint64_t candidate = magnitude(vector.eff(i));
    if (candidate < smallest) { smallest = candidate; pivot = i; }
  }
  const i64 scale = vector.eff(pivot);
  if (scale == 0) return;
  for (int index = 0; index < vector.k; ++index) {
    const i64 odd = static_cast<i64>(2 * index + 1);
    i64 expected;
    if (!checked_product(scale, odd, expected)) return;
    bool found = false;
    for (int i = 0; i < vector.k; ++i) {
      if (vector.eff(i) == expected) { found = true; break; }
    }
    if (!found) return;
  }
  i32 replacement = s.power(s.literal(vector.k), 2);
  if (scale != 1) replacement = s.product(s.literal(scale), replacement);
  out.push_back(replacement);
}

void rule_vector_sum_periodic(Store& s, i32 id, Out& out) {
  if (s.kind(id) != VSUM) return;
  const i64* key = s.key(id);
  const i32 vector_id = static_cast<i32>(key[1]);
  VecView vector = s.view(vector_id);
  const int count = vector.k;
  int period_length = -1;
  for (int period = 2; period <= count / 2; ++period) {
    bool non_constant = false;
    for (int i = 1; i < period; ++i) {
      if (vector.eff(i) != vector.eff(0)) { non_constant = true; break; }
    }
    if (!non_constant) continue;
    bool matches = true;
    for (int i = 0; i < count; ++i) {
      if (vector.eff(i) != vector.eff(i % period)) { matches = false; break; }
    }
    if (matches) { period_length = period; break; }
  }
  if (period_length < 0) return;
  const int repetitions = count / period_length;
  const int tail_length = count % period_length;
  i64 period_axes[kMaxAxes];
  for (int i = 0; i < period_length; ++i) period_axes[i] = vector.axis(i);
  i32 period_sum = s.vector_sum(s.select(vector_id, period_axes, period_length));
  std::vector<i32> terms;
  terms.push_back(s.product(s.literal(repetitions), period_sum));
  if (tail_length > 0) {
    i64 tail_axes[kMaxAxes];
    const int start = count - tail_length;
    for (int i = 0; i < tail_length; ++i) tail_axes[i] = vector.axis(start + i);
    terms.push_back(s.vector_sum(s.select(vector_id, tail_axes, tail_length)));
  }
  out.push_back(s.make_sum(terms));
}

void rule_vector_sum_multiplicity(Store& s, i32 id, Out& out) {
  if (s.kind(id) != VSUM) return;
  const i64* key = s.key(id);
  VecView vector = s.view(static_cast<i32>(key[1]));
  std::map<i64, std::vector<i64>> groups;
  for (int i = 0; i < vector.k; ++i) groups[vector.eff(i)].push_back(vector.axis(i));
  if (groups.size() < 2) return;
  bool has_repeated_value = false;
  for (const auto& [value, axes] : groups) {
    (void)value;
    if (axes.size() > 1) { has_repeated_value = true; break; }
  }
  if (!has_repeated_value) return;
  std::vector<std::pair<i64, i64>> multiplicities;
  std::vector<std::pair<i64, i64>> distinct_values;
  i64 compressed_axis = 0;
  for (const auto& [value, axes] : groups) {
    multiplicities.emplace_back(compressed_axis, static_cast<i64>(axes.size()));
    distinct_values.emplace_back(compressed_axis, value);
    ++compressed_axis;
  }
  out.push_back(s.dot(s.vector(multiplicities), s.vector(distinct_values)));
}

using RuleFn = void (*)(Store&, i32, Out&);
struct RuleRegistration { const char* id; RuleFn apply; };
const RuleRegistration kRuleRegistry[] = {
  {"gcd_extraction", rule_gcd},
  {"local_factor_transposition", rule_transpose},
  {"equal_coefficient_coalescing", rule_coalesce},
  {"minimum_baseline_peeling", rule_baseline},
  {"abel_suffix_transformation", rule_abel},
  {"radix_digit_transpose", rule_radix},
  {"unit_coefficient_extraction", rule_unit},
  {"ones_vector_reduction", rule_ones},
  {"uniform_vector_offset_distribution", rule_offset},
  {"constant_coefficient_block_split", rule_block},
  {"vector_sum_triangular_recognition", rule_vector_sum_triangular},
  {"vector_sum_odd_square_recognition", rule_vector_sum_odd_square},
  {"vector_sum_periodic_block_reduction", rule_vector_sum_periodic},
  {"vector_sum_multiplicity_coalescing", rule_vector_sum_multiplicity},
};
constexpr int kRuleCount = static_cast<int>(sizeof(kRuleRegistry) / sizeof(kRuleRegistry[0]));
const RuleRegistration* find_rule(const char* id) {
  if (id == nullptr) return nullptr;
  for (int i = 0; i < kRuleCount; ++i) {
    if (std::strcmp(kRuleRegistry[i].id, id) == 0) return &kRuleRegistry[i];
  }
  return nullptr;
}

// Parse the prefix-serialized initial expression (see native.py).
struct Parser {
  Store& s;
  const i64* p;
  const i64* end;
  i64 next() { if (p >= end) throw Invalid{}; return *p++; }
  i32 vec() {
    i64 t = next();
    if (t == 10) {
      i64 k = next();
      if (k <= 0 || k > kMaxAxes) throw Unsupported{};
      std::vector<std::pair<i64, i64>> comps;
      for (i64 i = 0; i < k; ++i) { i64 a = next(); i64 v = next(); comps.emplace_back(a, v); }
      return s.vector(comps);
    }
    if (t == 11) { i64 off = next(); return s.shifted(vec(), off); }
    throw Invalid{};
  }
  i32 expr(int depth = 0) {
    if (depth > kMaxPath) throw Unsupported{};
    i64 t = next();
    switch (t) {
      case 1: return s.literal(next());
      case 9: return s.triangular(next());
      case 2: { i32 l = vec(); i32 r = vec(); return s.dot(l, r); }
      case 3: return s.vector_sum(vec());
      case 4: { i64 n = next(); if (n < 2 || n > kMaxAxes) throw Unsupported{}; std::vector<i32> terms; for (i64 i = 0; i < n; ++i) terms.push_back(expr(depth + 1)); return s.sum(terms); }
      case 5: { i32 a = expr(depth + 1); i32 b = expr(depth + 1); return s.difference(a, b); }
      case 6: { i32 a = expr(depth + 1); i32 b = expr(depth + 1); return s.product(a, b); }
      case 7: { i32 a = expr(depth + 1); i32 b = expr(depth + 1); return s.quotient(a, b); }
      case 8: { i32 a = expr(depth + 1); i64 e = next(); return s.power(a, e); }
      default: throw Invalid{};
    }
  }
};

struct NodeRec {
  i32 expr;
  i32 depth;
  i64 acc;
  i32 parent;
  i32 rule;
  i32 app_index;
  i32 path_off;
  i32 path_len;
};

struct Item {
  i64 projected;
  i32 depth;
  i64 seq;
  i32 node;
  bool operator>(const Item& o) const {
    if (projected != o.projected) return projected > o.projected;
    if (depth != o.depth) return depth > o.depth;
    return seq > o.seq;
  }
};

}  // namespace

extern "C" {

int32_t rex_abi_version() { return REX_KERNEL_ABI_VERSION; }
int32_t rex_wire_format_version() { return REX_KERNEL_WIRE_FORMAT_VERSION; }
int32_t rex_native_rule_count() { return kRuleCount; }
const char* rex_native_rule_id(int32_t index) {
  return index < 0 || index >= kRuleCount ? nullptr : kRuleRegistry[index].id;
}
int32_t rex_max_axes() { return kMaxAxes; }
int32_t rex_max_rewrites() { return kMaxSteps; }
int32_t rex_max_path() { return kMaxPath; }
int32_t rex_max_expression_nodes() { return kMaxExpressionNodes; }
int64_t rex_max_applications() { return kMaxApplications; }
int64_t rex_max_expansions() { return REX_KERNEL_MAX_EXPANSIONS; }
int32_t rex_max_price_decimals() { return kMaxPriceDecimals; }
int32_t rex_integer_width_bits() { return REX_KERNEL_INTEGER_WIDTH_BITS; }

int32_t rex_best_first(
    const int64_t* program, int64_t program_len,
    const char* const* selected_rule_ids, int32_t selected_rule_count,
    const int64_t* rewrite_prices,     // one scaled exact price per selected stable rule ID
    const int64_t* primitive_prices,   // addition, subtraction, multiplication, exact_division, power, scaled
    int64_t max_expansions, int64_t max_rewrites, int64_t max_nodes, int64_t max_applications,
    RexOutcome* out) {
  if (out == nullptr) return 2;
  std::memset(out, 0, sizeof(RexOutcome));
  try {
    if (program == nullptr || primitive_prices == nullptr || program_len <= 0 ||
        max_expansions < 0 || max_rewrites < 0 || max_nodes <= 0 ||
        max_applications < 0 || selected_rule_count < 0) throw Invalid{};
    if (max_expansions > REX_KERNEL_MAX_EXPANSIONS) throw Unsupported{};
    if (max_rewrites > kMaxSteps || max_nodes > kMaxExpressionNodes ||
        max_applications > kMaxApplications || selected_rule_count > kMaxRules)
      throw Unsupported{};
    if (selected_rule_count > 0 && (selected_rule_ids == nullptr || rewrite_prices == nullptr)) throw Invalid{};
    std::vector<const RuleRegistration*> selected_rules;
    std::unordered_set<std::string> selected_ids;
    selected_rules.reserve(static_cast<size_t>(selected_rule_count));
    for (int i = 0; i < selected_rule_count; ++i) {
      const char* selected_id = selected_rule_ids[i];
      const RuleRegistration* registration = find_rule(selected_id);
      if (registration == nullptr) throw Unsupported{};
      if (!selected_ids.emplace(selected_id).second) throw Invalid{};
      selected_rules.push_back(registration);
    }
    Store store;
    Parser parser{store, program, program + program_len};
    i32 root = parser.expr();
    if (parser.p != parser.end) throw Invalid{};

    auto terminal = [&](i32 e) {
      const Info& in = store.info(e);
      i64 total = 0;
      for (int p = 0; p < P_COUNT; ++p) total = add_checked(total, mul_checked(in.counts[p], primitive_prices[p]));
      return total;
    };

    const i64 baseline = terminal(root);
    i64 best_total = baseline;
    i32 best_parent = -1, best_rule = -1, best_app = -1, best_path_off = 0, best_path_len = 0;

    std::vector<NodeRec> nodes;
    std::vector<i32> path_pool;
    std::unordered_map<i32, std::vector<std::pair<i32, i64>>> labels;
    std::priority_queue<Item, std::vector<Item>, std::greater<Item>> queue;
    i64 sequence = 0;

    nodes.push_back({root, 0, 0, -1, -1, -1, 0, 0});
    queue.push({baseline, 0, sequence++, 0});
    labels[root].push_back({0, 0});

    i64 expanded = 0, generated = 0;
    int32_t stop = 0;

    while (!queue.empty()) {
      Item item = queue.top();
      queue.pop();
      const NodeRec node = nodes[item.node];
      {
        auto it = labels.find(node.expr);
        bool live = false;
        if (it != labels.end())
          for (auto& l : it->second) if (l.first == node.depth && l.second == node.acc) { live = true; break; }
        if (!live) continue;
      }
      if (node.acc >= best_total) continue;
      if (expanded >= max_expansions) { stop = 1; break; }
      ++expanded;
      if (node.depth >= max_rewrites) continue;

      // applications_for: preorder walk x catalogue rules x candidates, consumed lazily.
      bool limit_hit = false;
      i32 app_index = 0;
      Out candidates;
      struct Frame { i32 expr; std::vector<i32> path; };
      std::vector<Frame> todo;
      todo.push_back({node.expr, {}});
      // Preorder: process a node, then its children in index order.
      while (!todo.empty() && !limit_hit) {
        Frame frame = std::move(todo.back());
        todo.pop_back();
        i32 kids[kMaxAxes + 8];
        int nk = store.children(frame.expr, kids);
        for (int r = 0; r < selected_rule_count && !limit_hit; ++r) {
          candidates.clear();
          selected_rules[static_cast<size_t>(r)]->apply(store, frame.expr, candidates);
          for (i32 replacement : candidates) {
            if (replacement == frame.expr) continue;
            if (generated >= max_applications) { limit_hit = true; break; }
            ++generated;
            i32 after = store.replace(node.expr, frame.path.data(), static_cast<int>(frame.path.size()), replacement);
            if (store.info(after).value != store.info(node.expr).value) throw Invalid{};
            const i32 this_app = app_index++;
            if (store.info(after).nodes > max_nodes) continue;
            i64 acc = add_checked(node.acc, rewrite_prices[r]);
            if (acc >= best_total) continue;
            i32 next_depth = node.depth + 1;
            auto& known = labels[after];
            bool dominated = false;
            for (auto& l : known) if (l.first <= next_depth && l.second <= acc) { dominated = true; break; }
            if (dominated) continue;
            known.erase(std::remove_if(known.begin(), known.end(),
                [&](const std::pair<i32, i64>& l) { return next_depth <= l.first && acc <= l.second; }), known.end());
            known.push_back({next_depth, acc});

            i64 projected = add_checked(acc, terminal(after));
            const bool improves = projected < best_total;
            const bool queued = next_depth < max_rewrites;
            if (!improves && !queued) continue;
            const i32 off = static_cast<i32>(path_pool.size());
            for (i32 step : frame.path) path_pool.push_back(step);
            const i32 plen = static_cast<i32>(frame.path.size());
            if (improves) {
              best_total = projected;
              best_parent = item.node; best_rule = r; best_app = this_app; best_path_off = off; best_path_len = plen;
            }
            if (queued) {
              nodes.push_back({after, next_depth, acc, item.node, r, this_app, off, plen});
              queue.push({projected, next_depth, sequence++, static_cast<i32>(nodes.size() - 1)});
            }
          }
        }
        // Children are visited in index order, so push them in reverse.
        for (int c = nk - 1; c >= 0; --c) {
          Frame child;
          child.expr = kids[c];
          child.path = frame.path;
          child.path.push_back(c);
          todo.push_back(std::move(child));
        }
      }
      // The Python loop re-checks the limit before discovering that the generator is spent.
      if (!limit_hit && generated >= max_applications) limit_hit = true;
      if (limit_hit) { stop = 2; break; }
    }

    // Reconstruct the best derivation: ancestors of best_parent, then the final step.
    out->status = 0;
    out->stop_reason = stop;
    out->expanded = expanded;
    out->generated = generated;
    out->baseline_total = baseline;
    out->best_total = best_total;
    if (best_parent >= 0) {
      std::vector<i32> chain;
      for (i32 n = best_parent; nodes[n].parent >= 0; n = nodes[n].parent) chain.push_back(n);
      std::reverse(chain.begin(), chain.end());
      int count = 0;
      auto emit = [&](i32 rule, i32 app, i32 off, i32 len) {
        if (count >= kMaxSteps || len > kMaxPath) throw Unsupported{};
        out->step_rule[count] = rule;
        out->step_app[count] = app;
        out->step_path_len[count] = len;
        for (i32 i = 0; i < len; ++i) out->step_path[count][i] = path_pool[off + i];
        ++count;
      };
      for (i32 n : chain) emit(nodes[n].rule, nodes[n].app_index, nodes[n].path_off, nodes[n].path_len);
      emit(best_rule, best_app, best_path_off, best_path_len);
      out->step_count = count;
    }
    return 0;
  } catch (const Overflow&) {
    out->status = 1;
  } catch (const Unsupported&) {
    out->status = 3;
  } catch (const Invalid&) {
    out->status = 2;
  } catch (const std::bad_alloc&) {
    out->status = 3;
  }
  return out->status;
}

}  // extern "C"
