## Part 2: Quantum Tools

## Mathematical Notation

The theory of quantum information relies heavily on linear algebra in finite dimensional spaces. Quantum states behave mathematically in an analogous way to physical vectors. Therefore, quantum computation takes place in a mathematical abstraction Linear Vector Space called Hilbert space. This allows us to represent wave functions as column vectors and quantum mechanical operators as matrices.

## Linear Vector Space

* In a 3-D space (Euclidean space), a vector quantity A is expressed as:

<!-- formula-not-decoded -->

ax, ay and az are 3-unit vectors mutually perpendicular and x, y and z are real scalars called the components of the vector.

Linear vector spaces abstract and generalize ordinary vectors by allowing the scalars to be complex numbers and by not being restricted to 3D.

* A mathematical notation known as Dirac notation (after the English physicist Paul Dirac) is used in quantum mechanics. In an n-dimensional space, a vector denoted as |𝛼〉 is formed from a linear combination of the vectors |𝑒1〉, |𝑒2〉…. |𝑒𝑛〉.

<!-- formula-not-decoded -->

|𝛼〉 is represented as an array as follows:

<!-- formula-not-decoded -->

The set of scalars (a1, a2, ...an) may be complex.

The set of vectors {|𝑒1〉, |𝑒2〉…. |𝑒𝑛〉} is said to span the space (sometimes called complete set) if every vector can be written as a linear combination of the members of this set.

Vector addition and scalar multiplication are closed operations on a vector space. This means that the operations are well defined and will never carry you outside the same vector space.

Example: Consider the complex vector space ℂ2, consisting of column vectors with two elements. Any arbitrary column vector with two elements could be written in the following way:

<!-- formula-not-decoded -->

We can then say that (10) and (01) span ℂ2 .

* The minimum set of linearly independent vectors that span the space is called a basis. The number of vectors of the basis is called the dimension of the space. In the 3D Euclidean space, the 3-unit vectors ax, ay and az are linearly independent and form an orthogonal basis for vectors in the 3D Euclidean space.
* Quantum mechanical operators are linear. An operator 𝑂̂ is linear if the following relationship holds:

<!-- formula-not-decoded -->

𝛼 and 𝛽 are complex numbers and |𝜓1〉 and |𝜓1〉 are vectors.

## Inner Product

While the cross product does not generalize to n-dimensional vector spaces, the dot product does and is called the inner product.

In quantum mechanics, it is very useful to introduce the Dirac notation for vectors.

𝐴 → |𝛼〉 This is called the ket vector.

𝐴+ → 〈𝛼| This is called the bra vector. 𝐴+is the conjugate transpose of A.

⟨𝛼|𝛽⟩ is therefore a 'bra-ket'.

<!-- formula-not-decoded -->

where 𝑎∗ is the complex conjugate of a.

The inner product of two vectors |𝛼〉 𝑎𝑛𝑑 |𝛽〉, written ⟨𝛼|𝛽⟩ is defined as:

<!-- formula-not-decoded -->

* The inner product is just a complex number.

* The inner product has the following properties:

- ⟨𝛼|𝛽⟩∗ = ⟨𝛽|𝛼⟩

<!-- formula-not-decoded -->

## Solution :

<!-- formula-not-decoded -->

<!-- formula-not-decoded -->

- The norm of the vector (generalization of the length of the vector) is defined as: ‖|𝛼〉‖=√⟨𝛼|𝛼⟩ ≥ 0. It is equal to zero only when |𝛼〉 = 0.

<!-- formula-not-decoded -->

## Solution :

<!-- formula-not-decoded -->

<!-- formula-not-decoded -->

- When ⟨𝛼|𝛼⟩ = 1, the vector |𝛼〉 is said to be normalized.

Let |𝛼〉= 𝑎1|𝑒1〉 + 𝑎2|𝑒2〉 +⋯𝑎𝑛|𝑒𝑛〉. For |𝛼〉 to be normalized, it must satisfy:

<!-- formula-not-decoded -->

- When ⟨𝛼|𝛽⟩ = 0, the two vectors are said to be orthogonal (generalization of the notion of perpendicular).
- An orthonormal set of vectors (each is normalized and mutually orthogonal) satisfies:

<!-- formula-not-decoded -->

<!-- formula-not-decoded -->

* Note that (10) and (01) are orthonormal.
* Note that (11) and ( 1 -1) are orthogonal but not normalized. We can normalize by dividing each one by its norm to make them orthonormal.

<!-- formula-not-decoded -->

- For |𝛼〉= 𝑎1|𝑒1〉 + 𝑎2|𝑒2〉 +𝑎3|𝑒3〉 +⋯𝑎𝑛|𝑒𝑛〉, where |𝑒1〉, |𝑒2〉,…. |𝑒𝑛〉 form an orthonormal basis, it is possible to obtain any component of the vector, say a1, by the following operation:

<!-- formula-not-decoded -->

<!-- formula-not-decoded -->

Example: Find a state in the basis {|0〉, |1〉} that is normalized and orthogonal

<!-- formula-not-decoded -->

## Solution:

<!-- formula-not-decoded -->

<!-- formula-not-decoded -->

Solving gives 𝑏 = ± 12 and 𝑎 = ∓ √3 2

- In the case where the basis is not discrete, but formed of functions, the inner product is represented by an integral as follows:

<!-- formula-not-decoded -->

## 2.1. The Qubit

Qubits are vectors in a vector space over the complex numbers ℂ called the Hilbert space ℋ.

We associate with each classical bit (0 and 1) a vector which will be called a quantum bit or a qubit:

<!-- formula-not-decoded -->

|0〉 and |1〉 are vectors in a 2-dimensional Hilbert space.

- {|0〉, |1〉} form the standard basis or the computational basis. The two vectors are orthonormal.
- ∗ {|0〉, |1〉} span the complex vector space ℂ2,
* A qubit can be in any linear superposition on this basis.

<!-- formula-not-decoded -->

<!-- formula-not-decoded -->

<!-- image -->

The inner product of a qubit must = 1 as will be justified in section 2.3.1.

𝛼0 and 𝛼1 are called amplitudes and may be complex numbers.

* Superposition is a concept very particular to the quantum world, and has no equivalent in our macroscopic world, where the concept of reality applies.
* The particle could be at state |0〉 with probability 𝛼02 or in state |1〉 with probability 𝛼12. After measurement, its state will collapse to either |0〉 or |1〉.
* The measurement is interpreted geometrically as the projection of the state on the measurement basis. The probability is the square of the length of the projection. All angles are in radian.

The qubit could be written as:

<!-- formula-not-decoded -->

<!-- formula-not-decoded -->

* A superimposed state is very fragile and therefore difficult to control. Therefore, any kind of interaction with its environment can destroy the superposition and the system collapses randomly into one of the states that constitute the superposition state; this process is known as decoherence. Decoherence has an undesirable effect on quantum systems. It destroys many possible advantages of quantum systems over classical systems. It is generally accepted now that reliable computation in the presence of decoherence is possible only by incorporating some form of quantum error correction.

<!-- image -->

Qubits must be isolated from the environment and at the same time controlled to be used in computation. These are two opposite requirements. The microwave pulse or laser light you use to control is a source of noise and heat. Every engineering decision is a compromise between control and isolation. The graph above shows the sources of errors:

Relaxation (Decoherence): A qubit takes a timescale T1 to lose its energy, which is today around hundreds µs. A quantum gate takes around hundreds of ns. So, a qubit can survive a few thousand gates before it collapses. This explains why quantum computer operates around 15 millikelvin to minimize relaxation.

Dephasing (Phase-Flip): The qubit loses the phase relationship between its 0 and 1 components due to stray magnetic fields and fluctuating charges nearby (|𝛼0|0〉 + 𝛼1|1〉 ↔ |𝛼0|0〉 - 𝛼1|1〉). Every quantum algorithm works by interference, by arranging for wrong answers to cancel and right answers to reinforce, and interference is entirely a phase effect. Dephasing attacks the exact thing that does the work. Its timescale is called T2, and it is usually shorter than T1. Magnetic shields and filters are used to minimized dephasing.

Gate Errors: The pulse that is supposed to rotate a qubit by exactly 90 degrees rotates it by 90.3. A pulse aimed at one qubit slightly tickles its neighbor. These errors are small per gate, currently a fraction of a percent for the best two-qubit gates, but they add up. Continuous calibration is a must.

Readout Errors (Bit-Flip): The qubit is in state 0 and the detector reports 1. This corrupts the answer even when the computation itself is perfect.

Suppose every gate succeeds 99.9 % of the time. For a quantum circuit containing 1000 gates, this is a chance of 37% to fail ! Useful circuits may need thousands of gates.

Two software strategies deal with these sources of error:

- 1- Error mitigation: It estimates the effect of errors and subtracts it. The calculations are repeated several times with different noises. Extrapolating back shows what the result would be with no noise at all.

2- Error correction: This is the true solution everyone is searching for. It depends on duplication of each qubit so that errors can be detected and undone. This is now one of the hottest fields of research. As we said in the introduction that Fault-Tolerant Quantum Computer is not achieved yet, with a promise from IBM to achieve it by 2029.

* Photon polarization is also used to represent different states. Horizontal polarization represents |0〉 while vertical polarization represents |1〉.
* We define also the {|+〉, |-〉} basis known as the Hadamard basis or the Sign basis, after Jacques Salomon Hadamard, a French mathematician (1865-1963).

<!-- formula-not-decoded -->

<!-- formula-not-decoded -->

This basis span ℂ2. This is an orthonormal basis set for ℂ2 and hence for qubits.

## 2.2 Systems of 2 Qubits

Suppose we have 2 separate qubits:

<!-- formula-not-decoded -->

We want to construct the joint state |𝜓〉𝐴𝐵.

The machinery required to do this is known as the tensor product. The operation symbol is ⊗

<!-- formula-not-decoded -->

<!-- formula-not-decoded -->

If |𝜓〉𝐴 and |𝜓〉𝐵 each belongs to the complex vector space ℂ2, then |𝜓〉𝐴𝐵 belongs to the complex vector space ℂ4.

* The tensor product gives all possible combinations of the two particles as a superposition of basic states of |𝜓〉𝐴 and |𝜓〉𝐵.
* The tensor product is also written as |𝜓〉𝐴|𝜓〉𝐵 or |𝜓𝐴𝜓𝐵〉.

<!-- formula-not-decoded -->

|𝜓〉𝐴 ⊗ |𝜓〉𝐵 ≠ |𝜓〉𝑩 ⊗ |𝜓〉𝐴 (Not commutative)

* The standard basis for 2 qubits is:

<!-- formula-not-decoded -->

<!-- formula-not-decoded -->

It is easy to prove that this is an orthonormal basis.

A general 2-qubit state in the standard basis will have the form:

<!-- formula-not-decoded -->

* The tensor product of two matrices A ⨂ B is defined as follows:

<!-- formula-not-decoded -->

<!-- formula-not-decoded -->

With A and B in two-dimensional Hilbert spaces, the product will be on a fourdimensional Hilbert space.

<!-- formula-not-decoded -->

This is a 4×4 matrix.

## 2.3. Measurement of Qubits

## 2.3.1. Measurement in the standard basis

It is required to measure |𝜓〉 = 𝛼0|0〉 + 𝛼1|1〉 in {|0〉, |1〉}.

In other words, if a measurement is performed on |𝜓〉, what is the probability P0 to find |0〉 and the probability P1 to find |1〉. Following the Born Rule, after Max Born, this is given by the following squared inner product:

<!-- formula-not-decoded -->

<!-- formula-not-decoded -->

<!-- formula-not-decoded -->

Alternatively:

<!-- formula-not-decoded -->

* Interestingly, there is no proof for the above rule. However, it works!!!
* This justifies why it is required to have 𝛼02 + 𝛼12 = 1
* Before measurement, the particle could be at state |0〉 with probability 𝛼02 or in state |1〉 with probability 𝛼12.
* After measurement, it is only going to be in state |0〉 (the state collapsed to |0〉) with probability 𝛼02 or in state |1〉 (the state collapsed to |1〉) with a probability 𝛼12 . We are now in one of the two classical states. This is called post measurement state.
* The above generalizes in a direct way to measure n-qubit state:

<!-- formula-not-decoded -->

- ℂ . The probabilities of outcome are 𝛼𝑗2 with ∑ 𝛼𝑗2 = 1 𝐾-1 𝑗=0 .

## 2.3.2. Measuring a qubit on another basis

It is possible to measure a qubit on another basis. Suppose that we need to measure |𝜓〉 = 𝛼|0〉 + 𝛽|1〉 in the orthonormal basis {|𝜈〉, |𝜈⊥〉}. To do so, we need to express the qubit in the new basis. That is to say that we need to find the amplitudes 𝛼̂ and 𝛽̂ such that:

<!-- formula-not-decoded -->

* Consider measuring |+〉 = 1 √2 (|0〉 + |1〉) in the Hadamard basis.

We can write |+〉 = 1|+〉 +0|-〉. Thus, the probability to measure |+〉 in the Hadamard basis is 1. You can easily check that measuring |+〉 in the standard basis gives 12. We thus see that the probabilities of measurement outcome depend on the basis in which we measure.

<!-- formula-not-decoded -->

* Consider measuring |𝜓〉 = 𝛼|0〉 + 𝛽|1〉 in the Hadamard basis.
- We can easily see that:

<!-- formula-not-decoded -->

This means that we obtain |+〉 with probability (𝛼+𝛽)2

2 and |-〉 with probability (𝛼-𝛽)2 2 .

The same result is obtained if we calculate:

<!-- formula-not-decoded -->

From the above, we can conclude that the Born rule applies even if the measurement is on another basis.

*A very important application of the above is that we can produce true random numbers. We prepare the state |+〉 = 1 √2 (|0〉 + |1〉) and measure it in the standard basis:

<!-- formula-not-decoded -->

<!-- formula-not-decoded -->

Since 𝑝0 = 𝑝1 = 12 , we have produced a perfect random number even though no randomness has been used. No classical machine can produce random numbers from scratch.

<!-- formula-not-decoded -->

* The same rule applies also in the case of 2 qubits.
* A more general view of measurement of quantum systems will be given later in this part.

To measure |𝜓〉 = 1 √2 (|00〉 + |11〉) in the standard basis of two qubits, we must calculate:

<!-- formula-not-decoded -->

## 2.4 Transformations on qubits

An operation on a qubit is done using a linear operator U that maps a state |𝜓𝑖𝑛〉 to another operator |𝜓𝑜𝑢𝑡〉.

<!-- formula-not-decoded -->

If |𝜓𝑖𝑛〉 ∈ ℂ𝑑 , then U is a 𝑑 ×𝑑 matrix with possibly complex elements. The operation U must preserve that ⟨𝜓𝑜𝑢𝑡|𝜓𝑜𝑢𝑡⟩ = 1.

⟨𝜓𝑜𝑢𝑡|𝜓𝑜𝑢𝑡⟩ = ⟨𝜓𝑖𝑛|𝑈+𝑈| 𝜓𝑖𝑛⟩ = 1, where 𝑈+ is the adjoint of U (conjugate transpose, 𝑈+ = (𝑈∗ )𝑇 ).

<!-- formula-not-decoded -->

This means that:

<!-- formula-not-decoded -->

An identity matrix has all diagonal elements = 1 and all other elements = 0. But we know that:

<!-- formula-not-decoded -->

Therefore:

<!-- formula-not-decoded -->

We call the matrix which satisfies this condition a unitary matrix.

Therefore, only unitary operations are allowed. They are also reversible. Their application twice brings to the initial state.

A unitary matrix is a complex square matrix whose columns (and rows) are orthonormal.

For square matrices, it is sufficient to show either 𝑈+𝑈 = 𝐼̂ or 𝑈𝑈+ = 𝐼̂.

## * Consider the matrix:

<!-- formula-not-decoded -->

Therefore, H is unitary.

<!-- formula-not-decoded -->

Similarly:

<!-- formula-not-decoded -->

H transforms the standard basis to the Hadamard basis. It creates a superposition state from a single qubit with equal probabilities 1/2. H is called the Hadamard transform.

## 2.5 Pauli Matrices

Pauli Matrices, commonly denoted as X, Y, and Z are unitary 2 ×2 matrices.

<!-- formula-not-decoded -->

<!-- formula-not-decoded -->

The Pauli X-matrix interchanges the standard basis vector.

<!-- formula-not-decoded -->

This is equivalent to NOT in classical computation. This is also known as the bit flip operation.

The Pauli Z- matrix acts on the standard basis by introducing a phase flip.

<!-- formula-not-decoded -->

It also interchanges the Hadamard basis (bit flip).

<!-- formula-not-decoded -->

The Pauli-Y matrix when acting upon the standard basis produces a bit flip and a phase flip.

<!-- formula-not-decoded -->

## 2.6 No Cloning Theorem

Unlike classical bits, arbitrary qubits cannot be copied. This is known as the no-cloning theorem.

The proof is done by contradiction. Let us assume that such unitary transformation exists.

<!-- formula-not-decoded -->

This is only correct for orthogonal states and for equal states. Clearly, for general states where 0 &lt; |⟨𝜓1|𝜓2⟩| &lt; 1, the above is wrong and therefore C cannot exist. This property means that a fundamental copy protection mechanism exists. This is very valuable in quantum encryption. This means also that if you fail to send a qubit, you cannot try again.

## 2.7 The Bloch Sphere

This is a geometrical representation of only a single qubit.

Consider the qubit |𝜓〉 = 𝛼0|0〉 + 𝛼1|1〉, 𝛼𝑗 ∈ ℂ and 𝛼02 +𝛼12 = 1.

The complex amplitudes could be written as:

<!-- formula-not-decoded -->

<!-- formula-not-decoded -->

Multiplying with any number of unit norm will not change the state.

<!-- formula-not-decoded -->

<!-- formula-not-decoded -->

obtain the following representation of the qubit:

<!-- formula-not-decoded -->

The above results in the Bloch sphere representation 𝜃 ∈ [0, 𝜋] and 𝜑 ∈ [0, 2𝜋]

z = |0&gt;

<!-- image -->

The |0〉 (𝜃 = 0, 𝜑 = 0) and |1〉 (𝜃 = 𝜋, 𝜑 = 0) are the poles of the sphere w.r.t z-axis. Other points of the sphere represent different qubits.

* On the Bloch sphere, |+〉 (𝜃 = 90, 𝜑 = 0)
- and |-〉 (𝜃 = -90, 𝜑 = 0) are the poles of the sphere w.r.t. the x-axis.
* The block sphere representation allows to view all single qubit operations as rotations on this sphere.

## 2.8 The Density Matrix (The Density Operator)

In this section, the density matrix (operator) formalism is introduced as it is the most general way to describe the state of a quantum system when it is a statistical mixture of a collection of systems called an ensemble. Members of the ensemble can be found in different quantum states with given probabilities.

A mixture is a process which prepares one or the other state. For example, a mixture between |+〉 and |-〉 with probabilities 0.75 and 0.25 respectively.

A superposition is a process which prepares one and the other. For example,

<!-- formula-not-decoded -->

## Mathematical Notation

* In an n-dimensional vector space, operators are represented by n × n matrices. For a certain basis {|𝑢𝑖〉}, the matrix A representing an operator 𝑨̂ is written as:

<!-- formula-not-decoded -->

The matrix representation of an operator is different when taken with respect to different basis. It is possible to find a diagonal representation of the density operator.

* The product of a ket |𝜓〉 with a bra 〈𝜑| , which is written as |𝜓〉〈𝜑|, is known as the outer product. This quantity is an operator.
* The completeness or the closure relation states that given a basis set {|𝜓𝑖〉} in n dimensions, the identity operator 𝐼̂ can be written as:

<!-- formula-not-decoded -->

Ex: Prove the closure relation for the standard basis

<!-- formula-not-decoded -->

## * Hermitian operator:

Hermitian operators play a very important role in quantum mechanics since operators that represent physical observables are Hermitian. They have the following important properties:

- 1- Their eigenvalues are real.
- 2- The eigenfunctions are orthogonal. We can easily normalize them to form an orthonormal basis.
* A linear operator M is Hermitian if 𝑀+ =𝑀.

(+ means the adjoint which is the conjugate transpose)

- To calculate the adjoint of an operator, we take the complex conjugate of all constants in the expression, replace all kets by bras and bras by kets.
- Hermitian operators commute with their adjoint: 𝑀+𝑀 =𝑀𝑀+

Ex: The adjoint of the operator 𝐴 = 2|0〉〈1| - 𝑖|1〉〈0| is 𝐴+ = 2|1〉〈0| + 𝑖|0〉〈1| Clearly, this is not a Hermitian operator.

Ex: The adjoint of the operator 𝐵 = -𝑖|0〉〈1| + 𝑖|1〉〈0| is 𝐵+ = 𝑖|1〉〈0| - 𝑖|0〉〈1| B is a Hermitian operator.

* To calculate the adjoint of a matrix:
- 1- Compute the transpose of the matrix (swap rows and columns)
- 2- Compute the complex conjugate of each element

The spectral decomposition theorem states that any Hermitian operator can be written in the form:

<!-- formula-not-decoded -->

Where |𝑢𝑗〉 is an eigenvector and 𝜆𝑗 is the corresponding eigenvalue of the operator M. Remember that the eigenvalues are the only possible outcomes of a measurement of an observable.

<!-- formula-not-decoded -->

<!-- formula-not-decoded -->

<!-- formula-not-decoded -->

* There exists an orthonormal basis which can diagonalized such operator.
* Positive semi-definite operator and definite operator: A Hermitian operator is positive semi-definite if all its eigenvalues are non-negative, i.e. 𝜆𝑗 ≥ 0. This condition is often denoted as M ≥ 0. If 𝜆𝑗 &gt; 0, it is called positive definite.
* Trace of a matrix: The trace of a matrix is the sum of its diagonal elements.
* Trace of an operator: The trace is taken by summing over inner products with the basis vectors 𝑇𝑟 (𝑀) = ∑ 〈𝑢𝑖|𝑀|𝑢𝑖〉 𝑖 where {|𝑢𝑖〉} is any orthonormal basis of ℂ𝑛 . The definition of the trace does not depend on the choice of the orthonormal basis. i.e., The trace is basis independent.

## Important Properties of the Trace

- 1- The trace of an outer product is the inner product 𝑇𝑟(|𝜓〉〈𝜑|) = ⟨𝜓|𝜑⟩
- 2- 𝑇𝑟(𝐴|𝜓〉〈𝜑|) = 〈𝜑|𝐴|𝜓〉
- 3- Tr (AB) = Tr(BA)
- 4- The trace of an operator is equal to the sum of its eigenvalues.
- 5- The trace is linear: 𝑇𝑟(𝛼𝐴) = 𝛼𝑇𝑟(𝐴) and Tr(A+B) = Tr(A)+ Tr(B)
- 6- The trace is cyclic: Tr(ABC)= Tr(BCA) = Tr(CAB)

* Let us prepare 2 states |𝜓1〉 and |𝜓2〉 with probabilities 𝑝1 and p2 = (1-p1) respectively.

This mixture between |𝜓1〉 and |𝜓2〉 is written using the concept of the outer product |𝜓〉〈𝜓| as:

<!-- formula-not-decoded -->

𝜌 is called the density operator. In general, for the state |𝜓𝑗〉 with probability 𝑝𝑗, the resulting mixture system will be in the state:

<!-- formula-not-decoded -->

## The density operator 𝝆 when representing a valid quantum state must satisfy the following:

- i- The density operator is Hermitian: 𝜌 = 𝜌+.
- positive- semidefinite, 𝜌 ≥ 0.
* The values along the diagonal of the density matrix are the probabilities of finding the system in the respective states. More generally, the matrix element 𝜌𝑛𝑛 is the average probability of finding the system in the state |𝑢𝑛〉 .

```
ii- Its trace is equal to 1: 𝑇𝑟(𝜌) = 1 iii- For every complex vector u, 〈𝑢|𝜌|𝑢〉 ≥ 0. We say that 𝜌 is
```

* 𝑇𝑟(𝜌) = 1 is simply because probabilities sum to one.

- iv- The off-diagonal elements (𝜌𝑚𝑛when 𝑚 ≠ 𝑛) of the density matrix are called coherences. Coherence is the capability of different components of a state to interfere with one another, i.e. to be in a quantum superposition. In a pure state or a state in a linear superposition there will be coherences and these terms are nonzero. Coherence is not present in a statistical mixture.
* The density matrix of a joint state 𝜌𝐴𝐵 of two states described by their density matrices 𝜌𝐴 and 𝜌𝐵 is given by the tensor product 𝜌𝐴 ⨂ 𝜌𝐵.
* A mixed state is a classical statistical mixture of two or more states. The state has no coherences. Therefore, the off-diagonal terms of the density operator are zero, that is, 𝜌𝑚𝑛 = 0 when 𝑚 ≠ 𝑛.

For mixed state, 𝑻𝒓(𝝆𝟐 ) &lt; 𝟏

* A completely (maximally) mixed state is when the probability for the system to be in each given state is identical. The density matrix is then given by 𝜌 = 1𝑛 𝐼̂ , where n is the dimension of the basis, and I is the identity matrix.

<!-- formula-not-decoded -->

<!-- formula-not-decoded -->

For n =2, a completely mixed state (the lower bound), 𝑇𝑟(𝜌2 ) = 12 .

As an example, let us construct the density matrix of the standard basis and of the Hadamard basis with equal probability = 12 .

<!-- formula-not-decoded -->

<!-- formula-not-decoded -->

These 𝜌 are an indication of a maximum mixed state. Each state has the same probability. The density matrix does not contain the information of how it was generated. It represents complete uncertainty about the state of the qubit.

* A pure state has nonzero off-diagonal terms. Since a diagonal representation could be found for a certain basis, a stronger criterion must be used to determine whether or not the density operator represents a mixed state or a pure state. This is the case on the other side of a completely mixed state.
* If a system is in the pure state |𝜓〉, the density operator is simply given by: 𝜌 = |𝜓〉〈𝜓| .

<!-- formula-not-decoded -->

Only, if a system is in a pure state, 𝑻𝒓(𝝆𝟐 ) = 𝑻𝒓(𝝆) = 𝟏

* The expectation value of an operator is the mean or average value of that operator with respect to a given quantum state. In other words, we are asking the following question: If a quantum state |𝜓〉 is prepared many times, and we measure a given operator A each time, what is the average of the measurement

results ? The expectation value of an operator A can be written in terms of the density operator as:

<!-- formula-not-decoded -->

## Proof:

Classically, the expectation value of an operator A is given by:

〈𝐴〉 = ∑ 𝑝𝑖𝜆𝑖 𝑖 , where 𝜆𝑖 is the outcome of the measurement, the eigenvalue corresponding to the eigenfunction 𝑢𝑖 and 𝑝𝑖 is the corresponding probability.

<!-- formula-not-decoded -->

<!-- formula-not-decoded -->

Where we have used the spectral decomposition theorem 𝐴 = ∑ 𝜆𝑖|𝑢𝑖〉〈𝑢𝑖| 𝑖 From the properties of the trace: 〈𝜓|𝐴|𝜓〉 = 𝑇𝑟(𝐴|𝜓〉〈𝜓|)

For a pure state: 𝜌 = |𝜓〉〈𝜓|

Hence: 〈𝐴〉 = 〈𝜓|𝐴|𝜓〉 = 𝑇𝑟(𝐴|𝜓〉〈𝜓|) = 𝑇𝑟(𝐴𝜌)

Example: Consider the following matrix:

<!-- formula-not-decoded -->

i- Show that it represents a valid density matrix

ii- Is this a mixed state ?

iii- Find 〈𝑋〉 for this state.

## Solution:

- i- We must prove that this is a Hermitian matrix.

<!-- formula-not-decoded -->

<!-- formula-not-decoded -->

The matrix is Hermitian.

<!-- formula-not-decoded -->

<!-- formula-not-decoded -->

<!-- formula-not-decoded -->

This equation has the roots: 𝜆1 = 0.87 and 𝜆2 = 0.13 The eigenvalues are real and positive.

ii-

<!-- formula-not-decoded -->

<!-- formula-not-decoded -->

This is a mixed state.

<!-- formula-not-decoded -->

Example: A system in the state |𝜓〉 = 1 √3| 𝑢1〉 + 𝑖√23 |𝑢2〉 where |𝑢𝑘〉 constitute an orthonormal basis. Write down the density operator and show that it has unit trace. Also find the matrix representation of 𝜌.

## Solution:

<!-- formula-not-decoded -->

<!-- formula-not-decoded -->

<!-- formula-not-decoded -->

The matrix representation of 𝜌 is:

<!-- formula-not-decoded -->

As expected, the sum of the diagonal elements is 1.

## 2.9. Measurement Theory

* Measurement in macroscopic systems in general has no effect on the post measurement state. In quantum mechanics, measurements alter the state of the system in an irreversible way, and the initial state is lost.
* Measurement of a qubit in a specified state means finding the probability that this qubit is in this specific state.
* The time evolution of a quantum system is trace preserving. Let the state of a system at t = 0 be |𝜓(0)〉. At time t, the state of a system becomes:
- |𝜓(𝑡)〉 = 𝑈|𝜓(0)〉 where 𝑈 = 𝑒 -𝑖𝐻𝑡/ℏ is a unitary evolution operator and H is the Hamiltonian. If the system is initially described by a density operator 𝜌𝑜, then the state at time t will be: 𝜌𝑡 = 𝑈𝜌𝑜𝑈+. This dynamic is trace-preserving, which means that 𝑇𝑟(𝜌𝑜 ) = 𝑇𝑟(𝜌𝑡 ) = 1
* A system measurement is described by trace decreasing quantum operations. The measurement operator Mm transforms a density operator 𝜌 according to:

<!-- formula-not-decoded -->

## 2.9.1. The projection operator and the Positive Operator-Valued Measure (POVM) formalism

We define a projection operator P which is Hermitian (P = P + ) and satisfies (P = P 2 ).

For the standard basis, the projection operators are:

<!-- formula-not-decoded -->

The complete set of orthogonal projection operators satisfying ∑ 𝑃𝑖 = 𝐼 𝑖 is called the Positive Operator-Valued Measure (POVM).

The probability of finding the n th outcome when a measurement is made is:

<!-- formula-not-decoded -->

Remember that the values along the diagonal of the density matrix are the probabilities of finding the system in the respective states.

After a measurement described by a projection operator 𝑃𝑛, the system will be in a state described by 𝜌′ .

<!-- formula-not-decoded -->

Example: For the state |𝜓〉 = 1 √5 |0〉 + 2 √5 |1〉, use the POVM formalism to calculate the probability of finding the system in the states |0〉 and |1〉.

## Solution:

The results are by inspection 15 and 45 respectively. Let us now try the density matrix formalism.

<!-- formula-not-decoded -->

<!-- formula-not-decoded -->

<!-- formula-not-decoded -->

<!-- formula-not-decoded -->

<!-- formula-not-decoded -->

<!-- formula-not-decoded -->

<!-- formula-not-decoded -->

<!-- formula-not-decoded -->

Example: A mixture has 75% in the |+〉 and 25% in the |-〉. A member of the

ensemble is drawn.

- i- What are the probabilities of finding the mixture in the |0〉 and |1〉 states.
- ii- Show that this is a mixed state independently on the used basis.

Contrast this mixture with the state √0.75 |+〉 +√0.25|-〉.

- iii- Show that this is a pure state.
- iv- Find the probability that a measurement of the pure state finds the system in |0〉 and |1〉.
- v- For the mixture, use the density operator formalism to show that after a
- measurement of the state |0〉, the state of the mixture collapses to |0〉〈0|.

## Solution:

- i- The density operator for the mixture is given by:

<!-- formula-not-decoded -->

<!-- formula-not-decoded -->

<!-- formula-not-decoded -->

<!-- formula-not-decoded -->

<!-- formula-not-decoded -->

<!-- formula-not-decoded -->

<!-- formula-not-decoded -->

<!-- formula-not-decoded -->

ii- The matrix representation of 𝜌 in the {|0〉, |1〉} basis is given by:

<!-- formula-not-decoded -->

<!-- formula-not-decoded -->

<!-- formula-not-decoded -->

<!-- formula-not-decoded -->

𝑇𝑟(𝜌2 ) = 58 &lt; 1 . This is a mixed state.

The matrix representation of 𝜌 in the {|+〉, |-〉} basis is given by:

<!-- formula-not-decoded -->

<!-- formula-not-decoded -->

<!-- formula-not-decoded -->

𝑇𝑟(𝜌2 ) = 58 &lt; 1 . This is the same result when the used basis {|0〉, |1〉}. This is a mixed state independently on the used basis.

iii- Let us now consider the state √0.75 |+〉 +√0.25|-〉.

<!-- formula-not-decoded -->

<!-- formula-not-decoded -->

<!-- formula-not-decoded -->

<!-- formula-not-decoded -->

<!-- formula-not-decoded -->

𝑇𝑟(𝜌2 ) = 1 This is a pure state.

iv- The probability to obtain |+〉 is 0.75 and the probability to obtain |-〉 is 0.25. The probability to obtain |0〉 and |1〉 could be calculated by writing the state in terms of |0〉 and |1〉.

<!-- formula-not-decoded -->

<!-- formula-not-decoded -->

<!-- formula-not-decoded -->

The results from the mixed state are different from the results from the pure state.

v- After measurement, the state of the ensemble collapses to another state whose density operator is given by:

<!-- formula-not-decoded -->

We start by recalling 𝜌 in the {|0〉, |1〉} basis from part i.

<!-- formula-not-decoded -->

The projection operator 𝑃0 = |0〉〈0|

<!-- formula-not-decoded -->

<!-- formula-not-decoded -->

<!-- formula-not-decoded -->

Therefore, after measurement, the state of the system becomes:

<!-- formula-not-decoded -->

## 2.9.2 Partial measurement

It is possible to make partial measurements on 2 qubits.

Its rule is illustrated in the next example.

Example: For |𝜓〉 = 𝛼00|00〉 + 𝛼01|01〉 +𝛼10|10〉 +𝛼11|11〉, calculate the probability of finding |0〉 in the first qubit and the post measurement state.

<!-- formula-not-decoded -->

<!-- formula-not-decoded -->

Example: For |𝜓〉 = (12 + 𝑖2) |00〉 + 12 |01〉 + 𝑖2 |11〉, calculate the probability of finding |0〉 in the first qubit and the post measurement state.

<!-- formula-not-decoded -->

## 2.10 Entanglement (Strong non-classical correlation)

Entanglement is the quantum phenomenon where spatially separated and without any direct interactions distant particles become permanently correlated, or dependent on each other's states and properties, to the extent that they effectively lose their individuality and, in many ways, behave as a single entity. This is a manifestation of the concept of nonlocality in quantum mechanics. This peculiar behavior has been repeatedly demonstrated in laboratory experiments. Einstein called it "Spooky action at distance" and in fact, he never accepted it. His point of view was that quantum mechanics is not complete and there is a "hidden variable" to be discovered. As we mentioned before in part I, John Bell in 1964 proved that entanglement is a fundamental aspect of the quantum world and thus quantum mechanics is complete. If we have an entangled pair of photons, then measuring the state for one will determine the state of the other systems. This is in contradiction with Heisenberg Uncertainty principle. This is why it was rejected by Einstein.

For example, when a pair of electrons are created together, a kind of correlation can exist between them. For example, one will have clockwise spin and the other will have anticlockwise spin. However, under quantum theory, a superposition is also possible, so that the two electrons can be considered to simultaneously have spins of clockwise-anticlockwise and anticlockwise-clockwise respectively. If the pair are then separated by any distance (without observing and thereby decohering them) and then later checked, the second particle can be seen to instantaneously take the opposite spin to the first, no matter how far apart they may be, and in total violation of the speed of light law.

Quantum holism is the fact that the quantum state of an entangled system can store more information than would be expected by considering the individual components of the system. This opens fascinating possibilities of massively parallel calculations as shown in quantum simulation and quantum computing.

Entangled states are by definition not separable. A state |𝜓〉𝐴𝐵 is entangled if and only if it cannot be written as the tensor product of two states.

|𝜓〉𝐴𝐵 ≠ |𝜓〉𝐴 ⊗ |𝜓〉𝐵 for any possible choice of |𝜓〉𝐴 and |𝜓〉𝐵.

Example: Show that the Bell state 1 √2 |00〉 + 1 √2 |11〉 is entangled.

## Solution:

|𝜓〉 = 1 √2 (1001) . Let us try to write it as:

<!-- formula-not-decoded -->

<!-- formula-not-decoded -->

This is impossible and hence the Bell state is a non-separable state.

Example: Show that the state |𝜓〉 = 1 √2 (|01〉 + |11〉) is not entangled

## Solution:

<!-- formula-not-decoded -->

<!-- formula-not-decoded -->

The EPR (Einstein-Podolsky-Rosen) pair is an example of an entangled state:

<!-- formula-not-decoded -->

The |𝐸𝑃𝑅〉 state is also termed the |𝜙+〉 state as one of the four Bell states:

<!-- formula-not-decoded -->

<!-- formula-not-decoded -->

They form a basis of a bi-particle quantum states.

* Two qubits could be correlated in one of the following ways:
- 1- Correlated, same state: The entangled qubit might be in the same state. The states are correlated but not necessarily opposites.
- 2- Correlated, opposite state: The entangled qubit might be in the state. The states are correlated and opposite.
- 3- Correlated, in another superposition: The entangled qubit might be in a different superposition state that is related to the state of the first qubit in a more complex way.

* Consider a source S that emits a pair of particles in the entangled state ( 1 √2 |0𝐴1𝑩〉 - 1 √2 |1𝐴0𝐵〉). One particle is sent to Alice (A) and the other is sent to Bob (B).

<!-- image -->

The measurements performed by Alice and Bob are disconnected. Alice measures 𝑝(|0𝐴〉) in the first qubit with probability 12 and the system for both Alice and Bob

<!-- formula-not-decoded -->

in his qubit is 1, in contradiction to the Heisenberg uncertainty principle. For EPR, this was an argument that quantum mechanics is incomplete and there must be a hidden variable to be discovered.

## Proof that the hidden variables do not exist

Consider a photon source producing identical photons in pairs. One photon is going to A and the other to B. Each pair has a probability to be different from the other ones.

<!-- image -->

A and B will randomly choose one of the 3 below polarizer to put in front of his incoming photon: 1 (vertical), 2 (120°), 3 (240°).

<!-- image -->

If the hidden variable assumption is correct, then each photon must have this information to tell him whether he can pass or not by the polarizer.

The different possibilities for the choices of the polarizers are shown in the below table.

|    |   A |   B |     |
|----|-----|-----|-----|
|  1 |   1 |   1 | Yes |
|  2 |   1 |   2 | No  |
|  3 |   1 |   3 | No  |
|  4 |   2 |   1 | No  |
|  5 |   2 |   2 | Yes |
|  6 |   2 |   3 | No  |
|  7 |   3 |   1 | No  |
|  8 |   3 |   2 | No  |
|  9 |   3 |   3 | Yes |

The hidden variables would make the probability of the photon to be measured by A and B ≥ 1/3. Still, there is a probability to pass if the two are not exactly the same but not perpendicular. This explains the (&gt;) sign. Experiments show that this probability is 0.25. This proves that there are no hidden variables.

* This does not mean that you can use entanglement to transmit messages at a speed faster than the speed of light. This is called the 'no signaling theorem'. All you can do is to create non-classical correlations between the sender and the receiver. This is because you do not transmit known information.

## Bell's Inequality

In 1964, J. Bell find an inequality that should be satisfied experimentally if the principles of locality and reality are assumed.

Therefore, a violation of this inequality excludes the principles of locality and reality. Experimentations with entangled systems violate the Bell inequality.

Assume that a source emits a large number of spin pairs 1 √2 (|+-〉 -|-+〉).

Both Alice and Bob can measure the polarization along any of 3 axes, a, b and c.

| Population              | Alice's particle                                                                                         | Bob's particle                                                                                          |
|-------------------------|----------------------------------------------------------------------------------------------------------|---------------------------------------------------------------------------------------------------------|
| N1 N2 N3 N4 N5 N₆ N7 N8 | (a+, b+, c+) (a+, b+, c−) (a+, b−, c+) (a +, b−, c−) (a−, b+, c+) (a−, b+, c−) (a−, b−, c+) (a−, b−, c−) | (a−, b−, c−) (a−, b−, c+) (a−, b+, c−) (a−, b+, c+) (a+, b−, c−) (a+, b−, c+) (a+, b+, c−) (a+, b+, c+) |

The results of the measurements of Alice and Bob must be perfectly uncorrelated for a spin state. The table shows the probabilities of their findings if the states were predetermined before the measurements.

(a+, b+, c+) means a measurement of + along the 3 axes.

Let p(a+, b+) denotes the probability that Alice measures a+ and Bob measures b+.

Since:

<!-- formula-not-decoded -->

<!-- formula-not-decoded -->

From the table, we can easily show the following inequality:

<!-- formula-not-decoded -->

This could be tested experimentally. This inequality always fails for quantum systems.

A more rigorous derivation defines a parameter S. If the hidden variable exists, the Bell inequality translates to 𝑆 ≤ 2. Quantum systems violate the Bell inequality with 𝑆 = 2√2 for maximally entangled states.

## Greenberger-Horne-Zeilinger (GHZ) states

These are 3 or more qubits entangled states (multiparticle entanglement).

<!-- formula-not-decoded -->

The GHZ state is a maximally entangled state of 3 qubits and play a central role in quantum communication, quantum sensing and quantum machine learning.