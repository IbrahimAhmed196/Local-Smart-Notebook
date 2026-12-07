## Software Project Management

LECTURE 3

DR.DINA FAWZY

## Outline

## Metrics for Process and Projects

- Introduction
- Software Metrics
- Process metrics
- Project metrics
- Direct and Indirect software measures
- Software Measurement
- Size-oriented Metrics
- Function-oriented Metrics
- Object-oriented Metrics
- Software Quality Metrics

## Introduction

Software process and project metrics are quantitative measures that enable software engineers to gain insight into efficiency of the software process and projects that are conducted using the process as a framework.

## Introduction

Basic quality &amp; productivity data (called measures) are collected.

These data are then analyzed, compared against past averages (for similar projects) , and assessed to determine whether productivity &amp; quality improvements have occurred.

## Introduction

Metrics also indicate problem areas in processes and projects which can then be rectified.

Project metrics contribute to process metrics.

## Introduction - Basic Terms

## What is Measurement?

- It is the act of obtaining a measure.
- It is a mechanism of objective evaluation.
- It enables managers and practitioners to improve software process.
- It assists in planning, tracking and controlling a software project and assessing product quality.

## Introduction - Basic Terms

## What is a Measure?

- A standard or unit of measurement, the extent, dimensions, capacity, etc., of anything, especially as determined by a standard.
- Measure is a direct numerical value assigned to an attribute.

## Examples:

* Number of defects = 50
* Lines of code = 10,000
* Development effort = 500 hours
* Number of requirements = 80

Think: "What value did we obtain?"

## Introduction - Basic Terms

## What is a Metric?

- A metric is a quantitative indicator, often calculated from one or more measures, used to evaluate or understand a software product, process, or project.
- example:

<!-- formula-not-decoded -->

IF

- Defects = 50
- LOC = 10,000

Then

<!-- formula-not-decoded -->

## Introduction - Basic Terms

## Difference between terms:

## Measure

- It is a value which does not provide enough information to make meaningful decisions

## Metric

- A comparison of two or more measures, e.g., temperature values over time, errors per KLOC

## Indicator

- Compares a metric against a baseline or expected result and helps in making decisions

## Software Measurement

## Software measurement can be categorized in two ways

- direct measures of software process and product
- indirect measures of software product

## Direct Measures

- of software process are
- Cost
- Line of Code (LOC)
- Execution Speed
- Defects

## Software Measurement

## Indirect Measures Of product are

- Usability
- Complexity
- Reliability
- Maintainability

## Software Metrics

Process Metrics: These are metrics that pertain to Process Quality. They are used to measure the efficiency and effectiveness of various processes.

Project Metrics: These are metrics that pertain to Project Quality. They are used to quantify defects, cost, schedule, productivity and estimation of various project resources and deliverables.

Product Metrics: These are metrics that pertain to Product Quality. They are used to measure cost, quality and the product's time-to-market.

Organizational Metrics: These metrics measure the impact of organizational economics, employee satisfaction, communication and organizational growth factors of the project.

## Size Oriented Metrics

These are project/product metrics derived by normalizing quality or productivity measures by considering the size of software that has been produced.

Assume that an organization maintains record of the following size-oriented measures for each project completed:

- Lines of code (LOC)
- Effort in person-months
- Project cost (in dollars)
- Number of pages of documentation
- Number of errors
- Number of people involved

## Size Oriented Metrics

To develop metrics that can be incorporated with other similar projects, we choose LOC as a normalization factor.

Hence the following set of size-oriented metrics can be developed for each project:

- Errors per KLOC (thousand lines of code)
- $ per KLOC
- Pages of documentation per KLOC

## Function Oriented Metrics

It is a project/product metric and a one of the most popularly used software estimation technique to measure the functional size of the software application.

It is a method or set rules to measure the amount of software functionalities of the software developed product.

It depends on logical view flow of the application i.e. the number of functionalities delivered to the users.

It is programming Language independent

## Function Point

## FP can be used to:

- Estimate cost and effort required to design, code and test the software
- Predict no. of errors that will be encountered during testing
- Predict the no. of components and/or project source lines in the implemented system

## Function Point

Following empirical relationship is used to compute Function Point (FP)

FP= count total x [0.65+ 0.01 x Σ(F i )]

F i (i=1 to 14 ) are VAF (Value adjustment factors) or simply 'adjustment values' based on answers to some questions.

Answer to these questions are on a scale of 0 (not applicable) to 5 (absolutely essential)

|   # | Value adjustment factors    | Meaning                                                 |
|-----|-----------------------------|---------------------------------------------------------|
|   1 | Data Communications         | Does the system communicate with other systems?         |
|   2 | Distributed Data Processing | Is processing distributed across multiple locations?    |
|   3 | Performance                 | Are response time or throughput requirements important? |
|   4 | Heavily Used Configuration  | Is the system running on heavily utilized hardware?     |
|   5 | Transaction Rate            | Does the system process many transactions?              |
|   6 | Online Data Entry           | Is data entered interactively online?                   |
|   7 | End-User Efficiency         | Does the system require high user efficiency?           |
|   8 | Online Update               | Are files updated online?                               |
|   9 | Complex Processing          | Does the system contain complicated processing logic?   |
|  10 | Reusability                 | Is the software designed for reuse?                     |
|  11 | Installation Ease           | Is installation/deployment complicated?                 |
|  12 | Operational Ease            | Is the system easy to operate and maintain?             |
|  13 | Multiple Sites              | Does the system operate at multiple locations?          |
|  14 | Facilitate Change           | How easily can the system be modified?                  |

## Each factor is usually rated from 0 to 5:

0 = No influence

1 = Incidental influence

2 = Moderate influence

3 = Average influence

4 = Significant influence

5 = Strong influence

## Function Point

Count total is calculated using the following information domain values:

- External inputs (EIs)
- External outputs (EOs)
- External inquiries (EQs)
- Internal logic files (ILFs)
- External interface files (EIFs)

<!-- image -->

## Function Point

Each information domain value is multiplied by a weighting factor (simple, average or complex) and all values are added to get count total.

## Function Point

## 1.External Inputs (EI)

It is a elementary input parameter which is used in functional point analysis process where the input data's to the application are arranged from the external sources like input screen or business documents or external database or external tables or files i.e. the inputs to the application from outside but within business criteria boundary.

## 2. External Outputs (EO)

In this elementary process the processed data will be sent to the output in externally i.e. the generated response in terms of log reports or files. This report or files are used as an input for other application. The output screen or reports are examples of EO.

## 3. External Inquiries (EI)

It is an elementary parameter, which provides relationship between input and output components to retrieve the response/output. The interrupts are the example of external inquiries.

## Function Point

## 4. Internal Logic Files (ILF)

In this process the group of logical data's are stored inside the system with related to the application standard. The input data's are processed by the application to stored in a file with logical structure. The database or directories are the examples of it.

## 5. External Logic Files (ELF)

It is also known as external interface files where the group of logical interrelated external files are stored for reference purpose and used by the software application. It is externally maintained to validate/get the data from that file. The shared database or shared systems are the examples of it.

## Weight Factor Table

| Parameters                 |   Weight Factors - Low |   Weight Factors - Average |   Weight Factors - High |
|----------------------------|------------------------|----------------------------|-------------------------|
| External Inputs (EI)       |                      3 |                          4 |                       6 |
| External Outputs (EO)      |                      4 |                          5 |                       7 |
| External Inquiries (EI)    |                      3 |                          4 |                       6 |
| Internal Logic Files (ILF) |                      7 |                         10 |                      15 |
| External Logic Files(ELF)  |                      5 |                          7 |                      10 |

## Function Point Algorithm

Step 1: To calculate Total Count (TC) Factor i.e. addition of all individual multiplication of respective weight factors and amount of parameter.

Step 2: Calculate Function Point (FP) by using given formula.

FP = TC *[0.65+0.01*∑ (Xi)] , where Xi = Addition of all given adjustment values.

## Example on FP

Scenario: Calculate productivity, documentation, and cost using function point for software application with multiple adjustments values: 5, 1, 0, 4, 3, 5, 4, 3, 4, 5, 2, 3, 4, 2 by using following given Data: The number of EI(Avg): 22,The number of EO(Low): 45,The number of EI(High): 6, The number of ILF(Avg): 5, The number of ELF(Low): 2. Effort:37 MM, Software technical documents: 250 pages, User related documents: 120 pages and Budgeting/Cost: $7520 per month. Solution: Total Cost Factor (TC) = (22*4) + (45*4) + (6*6) + (5*10) + (2*5) = 364 Function Point (FP) = TC *[0.65 + 0.01*∑ (Xi)] = 364 *[0.65 + 0.01*(5+1+0+4+3+ 5+4+3+4+5+ 2+3+ 4+2)] = 364 * [0.65 + 0.01*45] = 364 * [0.65 + 0.45] = 364 * 1.10 = 400.4

## Example on FP

## Productivity = FP/ Effort

= 400.4/37= 10.8

Total Page of Documentation (PD) = Software Technical Documents + User related documents

```
= 250 + 120 = 370 pages Documentation = PD/FP = 370/400.4 = 92 Cost of each Functionalities = COST / Productivity = $7520 / 10.8 = 696.2
```

## Object-oriented Metrics

Object-oriented (OO) metrics provide structured ways to evaluate software quality by measuring class complexity, inter-class relationships, and design characteristics.

They are essential for predicting maintainability, identifying design flaws, and improving software reliability.

## Object-oriented Metrics

| Metric                           | Meaning                              | Insight                                              |
|----------------------------------|--------------------------------------|------------------------------------------------------|
| WMC (Weighted Methods per Class) | Sum of method complexities           | Higher WMC → more complex, harder to maintain.       |
| DIT (Depth of Inheritance Tree)  | Levels of inheritance                | Higher DIT → increased complexity and reuse.         |
| NOC (Number of Children)         | Count of subclasses                  | High NOC → high reuse but greater impact of changes. |
| CBO (Coupling Between Objects)   | Number of classes a class depends on | High CBO → tight coupling, lower maintainability.    |

## Software Quality Metrics

## Measuring quality through

- Correctness
- It is degree to which software performs its required function
- Common measure= defects per KLOC
- Maintainability
- It is the ease with which a program can be
- Adapted if environment changes or
- Enhanced if customer desires
- Measured indirectly, e.g., Mean-time-of changes (MTTC)
- Maintainable programs -&gt; lower MTTC

## Software Quality Metrics

## ◦ Integrity

- System's ability to withstand (accidental &amp; intentional) attacks
- Two more attributes that help determine integrity
- threat = probability of attack within a given time (that causes failure)
- security = probability that an attack will be repeated
- Integrity = Σ [1 - (threat * (1 - security))]

## ◦ Usability

- It quantifies ease of use and learning (time)

## Reference - Process Metrics

Cost of quality: It is a measure of the performance of quality initiatives in an organization. It's expressed in monetary terms.

Cost of quality = (review + testing + verification review + verification testing + QA + configuration management + measurement + training + rework review + rework testing)/ total effort x 100.

Cost of poor quality: It is the cost of implementing imperfect processes and products. Cost of poor quality = rework effort/ total effort x 100.

Defect density: It is the number of defects detected in the software during development divided by the size of the software (typically in KLOC or FP)

Defect density for a project = Total number of defects/ project size in KLOC or FP

Review efficiency: defined as the efficiency in harnessing/ detecting review defects in the verification stage. Review efficiency = (number of defects caught in review)/ total number of defects caught) x 100

Testing Efficiency: Testing efficiency = 1 - ((defects found in acceptance)/ total no. of testing defects) x 100

Defect removal efficiency: Quantifies the efficiency with which defects were detected and prevented from reaching the customer.

Defect removal efficiency = (1 - (total defects caught by customer/ total no of defects)) x 100

Residual defect density = (total number of defects found by customer)/ (Total number of defects including customer found defects) x 100

## Reference- Project Metrics

Schedule Variance : Any difference between the scheduled completion of an activity and the actual completion is known as Schedule Variance. Schedule variance = ((Actual calendar days - Planned calendar days) + Start variance)/ Planned calendar days x 100

Effort Variance: Difference between the planned outlined effort and the effort required to actually undertake the task is called Effort variance. Effort variance = (Actual Effort - Planned Effort)/ Planned Effort x 100

Size Variance: Difference between the estimated size of the project and the actual size of the project (normally in KLOC or FP). Size variance = (Actual size - Estimated size)/ Estimated size x 100

Productivity (Project): It is a measure of output from a related process for a unit of input. Project Productivity = Actual Project Size / Actual effort expended in the project

Productivity (for test case preparation) = Actual no of test cases/ Actual effort expended in test case preparation.

Productivity (for test case execution) = Actual number of test cases / actual effort expended in testing.

Productivity (defect detection) = Actual number of defects (review + testing) / actual effort spent on (review + testing).

Productivity (defect fixation) = actual no of defects fixed/ actual effort spent on defect fixation.

Schedule variance for a phase: The deviation between planned and actual schedules for the phases within a project.

Schedule variance for a phase = (Actual Calendar days for a phase - Planned calendar days for a phase + Start variance for a phase)/ (Planned calendar days for a phase) x 100

Effort variance for a phase: The deviation between planned and actual effort for various phases within the project. Effort variance for a phase = (Actual effort for a phase - planned effort for a phase)/ (planned effort for a phase) x 100

## Thanks for Listening

ANY QUESTIONS!