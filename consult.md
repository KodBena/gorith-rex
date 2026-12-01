# Work Order: Rewrite Rules for Sparse Positive Integer Linear Forms

## 1. Goal
Define a catalogue of algebraic rewrite rules that transform a sparse positive integer linear form
\[
S(w, c) = \sum_{i=1}^{n} w_i\,c_i, \qquad 0 < w_1 < w_2 < \cdots < w_n, \quad c_i \in \mathbb{Z}_{>0},
\]
into an equivalent arithmetic expression or a reduced combination of sub-forms $S(w', c')$. Rules may be applied globally, applied locally to index subsets $I \subseteq \{1,\dots,n\}$, and composed recursively. In all examples below, terms are written as $w_i \cdot c_i$ respecting $w_1 < w_2 < \cdots < w_n$.

---

## 2. Methods / Rule Catalogue

### 2.1 Multiplicative Factoring and Restructuring

* **R1. Global GCD Extraction**
  * *Description:* Let $g_w = \gcd(w_1,\dots,w_n)$ and $g_c = \gcd(c_1,\dots,c_n)$. Rewrite $S(w,c) = (g_w g_c) \sum_{i=1}^n (w_i/g_w)(c_i/g_c)$.
  * *Example 1:* $14\cdot 6 + 21\cdot 9 + 35\cdot 15 = (7\cdot 3)\,(2\cdot 2 + 3\cdot 3 + 5\cdot 5) = 21\,(4 + 9 + 25)$.
  * *Example 2:* $15\cdot 4 + 25\cdot 7 + 40\cdot 3 = 5\,(3\cdot 4 + 5\cdot 7 + 8\cdot 3)$.

* **R2. Equal-Coefficient Coalescing**
  * *Description:* Partition the index set into level sets $I_k = \{i : c_i = k\}$ for distinct values $k \in \{c_1,\dots,c_n\}$. Rewrite $S(w,c) = \sum_{k} \left(\sum_{i \in I_k} w_i\right) k$, then sort the resulting weights.
  * *Example 1:* $3\cdot 8 + 5\cdot 11 + 7\cdot 8 + 12\cdot 11 = (3+7)\cdot 8 + (5+12)\cdot 11 = 10\cdot 8 + 17\cdot 11$.
  * *Example 2:* $4\cdot 6 + 9\cdot 6 + 17\cdot 6 = (4+9+17)\cdot 6 = 30\cdot 6$.

* **R3. Divisor Migration (Cross-Term Factor Swapping)**
  * *Description:* For selected indices $i$ and divisors $d_i \mid w_i$ (or $d_i \mid c_i$), substitute $w_i c_i = (w_i / d_i)(c_i d_i)$ (or $(w_i d_i)(c_i / d_i)$), then re-sort and coalesce equal weights or coefficients.
  * *Example 1:* $4\cdot 9 + 6\cdot 6 + 9\cdot 8 = 4\cdot 9 + 4\cdot 9 + 8\cdot 9 = (4+4+8)\cdot 9 = 16\cdot 9$.
  * *Example 2:* $5\cdot 14 + 12\cdot 7 + 21\cdot 4 = 10\cdot 7 + 12\cdot 7 + 12\cdot 7 = 34\cdot 7$.

* **R4. Difference-of-Squares Evaluation**
  * *Description:* For an individual term $w_i c_i$ where $w_i \equiv c_i \pmod 2$ and $|w_i - c_i|$ is small, rewrite $w_i c_i = a_i^2 - b_i^2$ with $a_i = (w_i + c_i)/2$ and $b_i = |w_i - c_i|/2$.
  * *Example 1:* $17\cdot 23 + 36\cdot 44 = (20^2 - 3^2) + (40^2 - 4^2) = 400 - 9 + 1600 - 16$.
  * *Example 2:* $47\cdot 53 = 50^2 - 3^2 = 2500 - 9$.

* **R5. Kronecker / Rank-1 Block Factoring**
  * *Description:* When a sub-block of $p \cdot q$ terms satisfies $w_{j,k} c_{j,k} = (u_j v_k)(a_j b_k)$, factor the sum as $\left(\sum_{j=1}^p u_j a_j\right)\left(\sum_{k=1}^q v_k b_k\right)$ plus a sparse residual if perturbed.
  * *Example 1:* $2\cdot 3 + 4\cdot 5 + 6\cdot 3 + 12\cdot 5 = (1+3)\,(2\cdot 3 + 4\cdot 5) = 4\cdot 26$.

---

### 2.2 Additive Splitting, Peeling, and Anchoring

* **R6. Baseline Coefficient Peeling (Horizontal Stripping)**
  * *Description:* Choose a positive baseline $b$ (commonly $b = \min_i c_i$ or the mode of $c$). Rewrite $S(w,c) = b \sum_{i=1}^n w_i + \sum_{c_i \neq b} w_i (c_i - b)$.
  * *Example 1:* $3\cdot 5 + 7\cdot 6 + 10\cdot 5 = 5\,(3+7+10) + 7\cdot 1 = 5\cdot 20 + 7$.
  * *Example 2:* $4\cdot 9 + 8\cdot 11 + 13\cdot 9 = 9\,(4+8+13) + 8\cdot 2 = 9\cdot 25 + 16$.

* **R7. Complement to Round Anchor**
  * *Description:* Decompose $w_i = R_i - \delta_i$ (or $c_i = R_i - \delta_i$), where $R_i$ is a round anchor ($a \cdot 10^k$ or $2^k$) and $|\delta_i|$ is small. Rewrite $S(w,c) = \sum_{i=1}^n R_i c_i - \sum_{i=1}^n \delta_i c_i$.
  * *Example 1:* $19\cdot 7 + 49\cdot 4 + 98\cdot 3 = (20\cdot 7 + 50\cdot 4 + 100\cdot 3) - (1\cdot 7 + 1\cdot 4 + 2\cdot 3)$.
  * *Example 2:* $12\cdot 99 + 25\cdot 98 = (12\cdot 100 + 25\cdot 100) - (12\cdot 1 + 25\cdot 2)$.

* **R8. Symmetric Midpoint Pairing**
  * *Description:* For a pair of indices $(i, j)$ with $w_i = M - d$ and $w_j = M + d$, rewrite $w_i c_i + w_j c_j = M(c_i + c_j) + d(c_j - c_i)$.
  * *Example 1:* $27\cdot 6 + 33\cdot 8 = 30\,(6+8) + 3\,(8-6) = 30\cdot 14 + 3\cdot 2$.
  * *Example 2:* $46\cdot 7 + 54\cdot 7 = 50\,(7+7) + 4\,(7-7) = 50\cdot 14$.

---

### 2.3 Finite Calculus and Progression Reductions

* **R9. Summation by Parts (Abel Suffix Transformation)**
  * *Description:* Define weight differences $\Delta w_1 = w_1$ and $\Delta w_i = w_i - w_{i-1} > 0$ for $i \ge 2$, and suffix sums $C_i = \sum_{j=i}^n c_j$. Rewrite $S(w,c) = \sum_{i=1}^n \Delta w_i\,C_i$.
  * *Example 1:* $2\cdot 5 + 3\cdot 4 + 4\cdot 7 = 2\,(5+4+7) + 1\,(4+7) + 1\cdot 7 = 2\cdot 16 + 11 + 7$.
  * *Example 2:* $10\cdot 3 + 11\cdot 6 + 12\cdot 2 = 10\,(3+6+2) + 1\,(6+2) + 1\cdot 2 = 10\cdot 11 + 8 + 2$.

* **R10. Affine Weight Decomposition (Arithmetic Progression Block)**
  * *Description:* On a sub-block where $w_{i_k} = a + k d$ for $k = 0,\dots,m$, rewrite $\sum_{k=0}^m w_{i_k} c_{i_k} = a \sum_{k=0}^m c_{i_k} + d \sum_{k=1}^m k\,c_{i_k}$.
  * *Example 1:* $11\cdot 3 + 15\cdot 2 + 19\cdot 5 = 11\,(3+2+5) + 4\,(1\cdot 2 + 2\cdot 5) = 11\cdot 10 + 4\cdot 12$.
  * *Example 2:* $7\cdot 4 + 10\cdot 4 + 13\cdot 4 + 16\cdot 4 = 4\cdot \frac{4\,(7+16)}{2} = 4\cdot 46$.

* **R11. Faulhaber / Polynomial Progression Collapse**
  * *Description:* On a sub-block of length $m$ where $w_{i_k}$ and $c_{i_k}$ are explicit polynomials in the step index $k$, replace $\sum_{k=1}^m w_{i_k} c_{i_k}$ with its closed-form polynomial in $m$.
  * *Example 1:* $1\cdot 1 + 2\cdot 2 + 3\cdot 3 + 4\cdot 4 + 5\cdot 5 = \frac{5(5+1)(2\cdot 5+1)}{6} = 55$.
  * *Example 2:* $1\cdot 5 + 2\cdot 4 + 3\cdot 3 + 4\cdot 2 + 5\cdot 1 = \binom{5+2}{3} = 35$.

* **R12. Geometric Block Reduction**
  * *Description:* On a sub-block where $w_{i_k} = a r^k$ and $c_{i_k} = c$ for $k=0,\dots,m$, replace the block sum with $a c \frac{r^{m+1}-1}{r-1}$.
  * *Example 1:* $2\cdot 7 + 4\cdot 7 + 8\cdot 7 + 16\cdot 7 = 7\cdot 2\,(2^4 - 1) = 14\cdot 15$.
  * *Example 2:* $3\cdot 5 + 9\cdot 5 + 27\cdot 5 = 5\cdot \frac{3\,(3^3 - 1)}{3 - 1} = 5\cdot 39$.

---

### 2.4 Basis Change, Modular Reduction, and Hierarchical Decomposition

* **R13. Radix-$B$ Digit Transpose**
  * *Description:* Expand $c_i = \sum_{k \ge 0} d_{i,k} B^k$ in base $B$ (e.g., $B=2$ or $B=10$) with $d_{i,k} \in \{0,\dots,B-1\}$, and transpose: $S(w,c) = \sum_{k \ge 0} B^k \left(\sum_{d_{i,k} > 0} w_i\,d_{i,k}\right)$.
  * *Example 1 ($B=2$):* $3\cdot 5 + 7\cdot 6 + 11\cdot 3 = 1\,(3+11) + 2\,(7+11) + 4\,(3+7) = 14 + 2\cdot 18 + 4\cdot 10$.
  * *Example 2 ($B=10$):* $4\cdot 12 + 9\cdot 23 = 10\,(4\cdot 1 + 9\cdot 2) + (4\cdot 2 + 9\cdot 3) = 10\cdot 22 + 35$.

* **R14. Signed-Digit / Non-Adjacent Form (NAF) Recoding**
  * *Description:* Expand $c_i = \sum_{k \ge 0} s_{i,k} B^k$ using signed digits $s_{i,k} \in \{-(B-1),\dots,B-1\}$ to minimize total non-zero digits before transposing by powers of $B$.
  * *Example 1 ($B=2$):* $5\cdot 7 + 9\cdot 15 = 5\,(8 - 1) + 9\,(16 - 1) = 8\cdot 5 + 16\cdot 9 - (5 + 9)$.
  * *Example 2 ($B=2$):* $6\cdot 14 + 11\cdot 15 = 6\,(16 - 2) + 11\,(16 - 1) = 16\,(6 + 11) - (6\cdot 2 + 11\cdot 1)$.

* **R15. Euclidean Quotient-Remainder Splitting (Modulo-$M$ Bucketing)**
  * *Description:* For a fixed modulus $M$, write $w_i = M q_i + r_i$ with $0 \le r_i < M$. Group residues and quotients: $S(w,c) = M \sum_{q_i > 0} q_i c_i + \sum_{r=1}^{M-1} r \left(\sum_{r_i = r} c_i\right)$.
  * *Example 1 ($M=10$):* $12\cdot 4 + 23\cdot 5 + 31\cdot 2 = 10\,(1\cdot 4 + 2\cdot 5 + 3\cdot 2) + (2\cdot 4 + 3\cdot 5 + 1\cdot 2)$.
  * *Example 2 ($M=5$):* $7\cdot 3 + 12\cdot 4 + 17\cdot 2 = 5\,(1\cdot 3 + 2\cdot 4 + 3\cdot 2) + 2\,(3 + 4 + 2) = 5\cdot 17 + 2\cdot 9$.

* **R16. Hierarchical Scale Partitioning (Block Horner Decomposition)**
  * *Description:* Partition the index set into scale blocks $B_0, B_1, \dots, B_m$ where weights in $B_k$ share a scale factor $S^k$. Factor $S^k$ from each block and evaluate via Horner's scheme.
  * *Example 1:* $2\cdot 3 + 5\cdot 4 + 20\cdot 7 + 50\cdot 2 = (2\cdot 3 + 5\cdot 4) + 10\,(2\cdot 7 + 5\cdot 2)$.
  * *Example 2:* $3\cdot 2 + 4\cdot 5 + 30\cdot 6 + 300\cdot 4 = 3\cdot 2 + 4\cdot 5 + 10\,\big(3\cdot 6 + 10\,(3\cdot 4)\big)$.

* **R17. Binomial Basis Reduction (Hockey-Stick Collapse)**
  * *Description:* When weights or coefficients on a sub-block match binomial coefficients $\binom{k+p}{p}$, reduce the sum via the identity $\sum_{k=0}^m \binom{k+p}{p} = \binom{m+p+1}{p+1}$.
  * *Example 1:* $1\cdot 4 + 3\cdot 4 + 6\cdot 4 + 10\cdot 4 = 4 \sum_{k=1}^4 \binom{k+1}{2} = 4\,\binom{6}{3} = 4\cdot 20$.
  * *Example 2:* $1\cdot 7 + 4\cdot 7 + 10\cdot 7 + 20\cdot 7 = 7 \sum_{k=1}^4 \binom{k+2}{3} = 7\,\binom{7}{4} = 7\cdot 35$.

---

## 3. Cost Configuration Note
Every rewrite rule $R_k$ in this catalogue, as well as every terminal primitive arithmetic operation (addition, subtraction, table-lookup multiplication, radix shift, and division by a small constant), is parameterized by a configurable numeric cost $\theta(R_k, \text{context}) \in \mathbb{R}_{\ge 0}$. The rewrite engine must expose these cost parameters as mutable weights without hardcoded priorities, allowing the downstream learner to optimize rule selection and composition paths by minimizing total accumulated expression cost.
You have pinpointed the exact structural limitation of the first catalogue: most of those rules treat $w \in V$ and $c \in V^*$ as living in separate spaces (fixing $w$ and acting linearly on $c$, or vice versa). 

To answer your second question directly: **No, $a\cdot b + b\cdot a = 2ab$ was not fully captured in the original catalogue.** Rule R3 (*Divisor Migration*) could only reach it when one factor divided the other; if $\gcd(a,b)=1$—say, $3\cdot 17 + 17\cdot 3$—a purely divisor-based rule without an explicit transposition operator misses it completely.

Why? Because in a strict linear-form view, $w_i$ (weights) and $c_i$ (coefficients) have "different types." Once we recognize that **both $w_i$ and $c_i$ live in the same commutative ring $\mathbb{Z}$**, and that $\sum w_i c_i$ is a **bilinear pairing**, two new classes of transformations open up:

1. **Ring-Level Multiplicative Symmetries** (exploiting $w_i c_i = c_i w_i$ and $w_i w_j - w_j w_i = 0$ to cross the boundary between $w$ and $c$).
2. **True Bilinear Transformations** (applying dual operators $(A^\top w)^\top (A^{-1} c)$ or rank-1 outer-product decompositions to $w$ and $c$ simultaneously).

Here is a deep dive into both.

---

### Part 1: Multiplicative Symmetries & Cross-Boundary Value Preservations
*(Erasing the barrier between $w$ and $c$)*

#### 1. Local Transposition (Commutative Folding)
* **The Algebra:** The group $(\mathbb{Z}/2\mathbb{Z})^n$ acts on the form by independently flipping $(w_i, c_i) \leftrightarrow (c_i, w_i)$ for any subset of indices $I \subseteq \{1,\dots,n\}$, followed by re-sorting the weights and coalescing collisions.
* **Why it matters:** Beyond the direct $a\cdot b + b\cdot a = 2ab$ collapse, flipping a subset of terms can expose hidden equal coefficients, hidden arithmetic progressions, or hidden common factors that were stranded on the wrong side of the multiplication sign.
* **Examples:**
  * *Direct symmetry:* $7\cdot 19 + 19\cdot 7 \xrightarrow{\text{flip } i=2} 7\cdot 19 + 7\cdot 19 = 14\cdot 19$.
  * *Three-way cross-collapse:* $3\cdot 17 + 11\cdot 17 + 17\cdot 6 \xrightarrow{\text{flip } i=3} (3 + 11 + 6)\cdot 17 = 20\cdot 17 = 340$.

#### 2. Cross-GCD Extraction (Prime-Pool Refactoring)
* **The Algebra:** Consider a 2-term sub-form $w_1 c_1 + w_2 c_2$ where $\gcd(w_1, w_2) = 1$ and $\gcd(c_1, c_2) = 1$. Linear factoring sees nothing. However, multiplication only cares about the combined prime multiset of $m_i = w_i c_i$. Let $g_{12} = \gcd(w_1, c_2)$ and $g_{21} = \gcd(c_1, w_2)$. We can factor out the **cross-GCD** $G = g_{12} g_{21}$:
  \[
  w_1 c_1 + w_2 c_2 = (g_{12} g_{21}) \left[ \left(\frac{w_1}{g_{12}}\right)\left(\frac{c_1}{g_{21}}\right) + \left(\frac{w_2}{g_{21}}\right)\left(\frac{c_2}{g_{12}}\right) \right]
  \]
* **Example:**
  * Evaluate $3\cdot 10 + 5\cdot 21$.
  * Here $\gcd(3,5)=1$ and $\gcd(10,21)=1$.
  * Cross-GCD: $\gcd(3, 21) = 3$ and $\gcd(10, 5) = 5$, giving $G = 3 \times 5 = 15$:
    \[
    3\cdot 10 + 5\cdot 21 = 15\,(1\cdot 2 + 1\cdot 7) = 15\cdot 9 = 135.
    \]

#### 3. Zero-Sum $w_i w_j$ Pivot ($2\times 2$ Determinant Row-Operation)
* **The Algebra:** Embed a two-term sum as a $2\times 2$ determinant:
  \[
  w_1 c_1 + w_2 c_2 = \det \begin{pmatrix} w_1 & -w_2 \\ c_2 & c_1 \end{pmatrix}
  \]
  Adding $k$ times Row 1 to Row 2 preserves the determinant, which algebraically injects $0 = k(w_1 w_2 - w_2 w_1)$:
  \[
  w_1 c_1 + w_2 c_2 = w_1(c_1 - k w_2) + w_2(c_2 + k w_1)
  \]
  (Dually, using column operations: $w_1 c_1 + w_2 c_2 = (w_1 + k c_2)c_1 + (w_2 - k c_1)c_2$.)
* **Why it's "outside the box":** This rule keeps $w_1, w_2$ fixed, but **uses the weights to reduce the coefficients**! In standard linear algebra this is illegal (adding a vector in $V$ to a covector in $V^*$), but in $\mathbb{Z}$ it is an exact identity. Whenever $c_1$ is close to a multiple of $w_2$, it annihilates $c_1$.
* **Example:**
  * Evaluate $7\cdot 16 + 15\cdot 3$.
  * Notice $c_1 = 16$ is right next to $w_2 = 15$. Apply the $w_1 w_2$ pivot with $k = 1$:
    \[
    7\cdot 16 + 15\cdot 3 = 7\,(16 - 15) + 15\,(3 + 7) = 7\cdot 1 + 15\cdot 10 = 157.
    \]

---

### Part 2: True Bilinear & Dual-Space Transformations
*(Operating on $w$ and $c$ simultaneously)*

#### 4. Coefficient Teleportation (Bilinear Commutator Swap)
* **The Algebra:** What if the "easy" multiplications are mismatched across indices—e.g., $w_1$ wants to multiply $c_2$, and $w_2$ wants to multiply $c_1$? We can swap the pairing of any two terms by paying their **bilinear commutator**:
  \[
  w_1 c_1 + w_2 c_2 = \underbrace{w_1 c_2 + w_2 c_1}_{\text{teleported pairing}} + \underbrace{(w_2 - w_1)(c_2 - c_1)}_{\text{commutator defect}}
  \]
* **Why it matters:** If two adjacent weights $w_1, w_2$ are close ($w_2 - w_1$ is small, e.g., $1$ or $2$), the commutator cost is tiny, allowing you to freely permute $c_1$ and $c_2$ to create round products (like $12 \times 25$ or $16 \times 25$) or common factors.
* **Examples:**
  * Evaluate $12\cdot 8 + 13\cdot 25$.
  * Here $25$ is stranded on $13$, while $12$ (a multiple of $4$) is right next door, and $w_2 - w_1 = 1$. Teleport $25$ onto $12$:
    \[
    12\cdot 8 + 13\cdot 25 = 12\cdot 25 + 13\cdot 8 + (13 - 12)(25 - 8) = 300 + 104 + 1\cdot 17 = 421.
    \]
  * Evaluate $14\cdot 25 + 16\cdot 7$.
  * Teleport $25$ onto $16$ and $7$ onto $14$ ($w_2 - w_1 = 2$):
    \[
    14\cdot 25 + 16\cdot 7 = 14\cdot 7 + 16\cdot 25 + (16 - 14)(7 - 25) = 98 + 400 - 2\cdot 18 = 462.
    \]

#### 5. Bilinear Centering (Covariance / Rank-1 Mean Split)
* **The Algebra:** Instead of anchoring only $w$ or only $c$, choose a joint anchor $(\bar{w}, \bar{c})$ (typically round numbers near the means of $w$ and $c$). Let $\delta_i = w_i - \bar{w}$ and $\epsilon_i = c_i - \bar{c}$. Then:
  \[
  \sum_{i=1}^n w_i c_i = n\,\bar{w}\,\bar{c} + \bar{w}\sum_{i=1}^n \epsilon_i + \bar{c}\sum_{i=1}^n \delta_i + \sum_{i=1}^n \delta_i \epsilon_i
  \]
* **Why it matters:** In statistics, this is the identity $\mathbb{E}[WC] = \mu_W \mu_C + \text{Cov}(W,C)$. For mental calculation on clustered weights and coefficients:
  1. $\sum \delta_i$ and $\sum \epsilon_i$ cancel out to $0$ (or tiny single-digit integers), and are multiplied only by the round numbers $\bar{c}$ and $\bar{w}$.
  2. The remaining bilinear form $\sum \delta_i \epsilon_i$ consists purely of tiny single-digit offsets.
* **Example:**
  * Evaluate $18\cdot 29 + 20\cdot 33 + 22\cdot 28$.
  * Center at $(\bar{w}, \bar{c}) = (20, 30)$.
  * Offsets: $\delta = (-2, 0, +2)$ and $\epsilon = (-1, +3, -2)$.
  * Notice $\sum \delta_i = 0$ and $\sum \epsilon_i = 0$—both linear cross-terms vanish completely!
    \[
    18\cdot 29 + 20\cdot 33 + 22\cdot 28 = 3(20)(30) + \big((-2)(-1) + 0(3) + 2(-2)\big) = 1800 + 2 - 4 = 1798.
    \]

#### 6. Unimodular Dual Shear ($SL_2(\mathbb{Z})$ Euclidean Step)
* **The Algebra:** For any invertible matrix $A \in SL_2(\mathbb{Z})$, $w^\top c = (A^\top w)^\top (A^{-1} c)$. Choosing the elementary shear matrix $A = \begin{pmatrix} 1 & 0 \\ -k & 1 \end{pmatrix}$ gives:
  \[
  w_1 c_1 + w_2 c_2 = w_1(c_1 + k c_2) + (w_2 - k w_1) c_2
  \]
* **Why it matters:** Standard summation by parts (Abel's lemma) is just the special case $k=1$. Allowing arbitrary $k = \lfloor w_2 / w_1 \rceil$ turns summation by parts into the **Euclidean Algorithm** on the weights: you can instantly crush a large awkward weight $w_2$ down to $w_2 \bmod w_1$ while accumulating $k c_2$ onto $c_1$.
* **Example:**
  * Evaluate $7\cdot 4 + 22\cdot 3$ (coprime weights, coprime coefficients, no cross-GCD).
  * Since $22 = 3\cdot 7 + 1$, shear with $k = 3$:
    \[
    7\cdot 4 + 22\cdot 3 = 7\,(4 + 3\cdot 3) + (22 - 3\cdot 7)\cdot 3 = 7\cdot 13 + 1\cdot 3 = 91 + 3 = 94.
    \]

#### 7. Hadamard Polarization (Gaussian Integer Rotation by $1+i$)
* **The Algebra:** Viewing $w_1 c_1 + w_2 c_2 = \text{Re}\big((w_1 + i w_2)(c_1 - i c_2)\big)$ in the Gaussian integers $\mathbb{Z}[i]$, multiplying and dividing by the Gaussian prime $1+i$ yields the bilinear polarization identity:
  \[
  w_1 c_1 + w_2 c_2 = \frac{(w_1 + w_2)(c_1 + c_2) + (w_1 - w_2)(c_1 - c_2)}{2}
  \]
  Whenever $w_1 \equiv w_2 \pmod 2$ (or $c_1 \equiv c_2 \pmod 2$), the division by $2$ can be absorbed before multiplying:
  \[
  w_1 c_1 + w_2 c_2 = \left(\frac{w_1 + w_2}{2}\right)(c_1 + c_2) + \left(\frac{w_1 - w_2}{2}\right)(c_1 - c_2)
  \]
* **Why it matters:** Two terms that have no common factors and no individual roundness can have both a round sum $(w_1 + w_2)$ *and* a round sum $(c_1 + c_2)$.
* **Example:**
  * Evaluate $13\cdot 17 + 27\cdot 23$.
  * Neither term factors nicely, and $c_1 \neq c_2$. But $\frac{13+27}{2} = 20$ and $17+23 = 40$:
    \[
    13\cdot 17 + 27\cdot 23 = 20\cdot 40 + (-7)(-6) = 800 + 42 = 842.
    \]

#### 8. Diagonal Square Completion (Karatsuba / Norm Identity)
* **The Algebra:** When $w$ and $c$ are equal or nearly equal ($c_i = w_i + \epsilon_i$), the bilinear form is a perturbed quadratic norm $\sum w_i^2 + \sum w_i \epsilon_i$. For a pair of squares, we can trade two squares for one square of a sum and a cross-product:
  \[
  w_1^2 + w_2^2 = (w_1 + w_2)^2 - 2 w_1 w_2 = (w_1 - w_2)^2 + 2 w_1 w_2
  \]
  More generally, for any 2-term bilinear form:
  \[
  w_1 c_1 + w_2 c_2 = (w_1 + w_2)(c_1 + c_2) - (w_1 c_2 + w_2 c_1)
  \]
* **Why it matters:** If $w_1 + w_2$ and $c_1 + c_2$ are round *and* the cross-combination $w_1 c_2 + w_2 c_1$ collapses via Cross-GCD or Transposition, a hard 2-term form reduces to a round multiplication minus a collapsed product.
* **Example:**
  * Evaluate $6\cdot 11 + 14\cdot 9$.
  * Here $w_1 + w_2 = 20$ and $c_1 + c_2 = 20$. Meanwhile, the cross-terms $6\cdot 9 + 14\cdot 11$ or the commutator swap give:
    \[
    6\cdot 11 + 14\cdot 9 = 6\cdot 9 + 14\cdot 11 + (14-6)(9-11)
    \]
    Or via Hadamard Polarization directly: $\frac{6+14}{2}(11+9) + \frac{6-14}{2}(11-9) = 10\cdot 20 + (-4)(2) = 192$.

---

### Summary of the Structural Shift
If we view the state of the problem as a $2 \times n$ integer matrix
\[
M = \begin{pmatrix} w_1 & w_2 & \cdots & w_n \\ c_1 & c_2 & \cdots & c_n \end{pmatrix},
\]
the original catalogue only applied **row-wise linear operations** coupled by scaling. The rules above generate the full group of value-preserving transformations on $M$:
1. **Column flips** $\begin{pmatrix} w_i \\ c_i \end{pmatrix} \mapsto \begin{pmatrix} c_i \\ w_i \end{pmatrix}$ (Local Transposition).
2. **Prime-factor redistribution** within and across columns (Cross-GCD).
3. **Symplectic / Determinant pivots** coupling $w_i$ into $c_i$ ($w_i w_j$ Pivot).
4. **Column-pair permutations with commutator correction** (Coefficient Teleportation).
5. **Simultaneous $SL_n(\mathbb{Z})$ column operations** (Unimodular Shear & Hadamard Polarization).
6. **Rank-1 mean-field extraction** (Bilinear Centering).
