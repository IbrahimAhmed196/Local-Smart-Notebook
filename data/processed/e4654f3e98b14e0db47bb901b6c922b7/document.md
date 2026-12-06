## Software Project Management

LECTURE 4

DR.DINA FAWZY

## Software Project Planning

Software project planning is task, which is performed before the production of software actually starts.

Probably the most time-consuming project management activity.

The objective of software project planning is to provide a framework for manager to make reasonable estimates of resources, costs and schedules

Plans must be regularly revised as new information becomes available.

## Software Project Planning

Software project planning encompasses five major activities

- Estimation
- Scheduling
- Risk analysis
- Quality management planning
- Change management planning

## Software Project Planning

Estimation determines howmuch money, effort, resources, and time it will take to build a specific system or product

## The software team first estimates

- The work to be done
- The resources required
- The time that will elapse from start to finish

Then they establish a project schedule that

- Defines tasks and milestones
- Identifies who is responsible for conducting each task
- Specifies the inter-task dependencies

## Observations on Estimation

- Planning requires technical managers and the software team to make an initial commitment
- Past experience can aid greatly
- The availability of historical information has a strong influence on estimation risk
- When software metrics are available from past projects
- Estimates can be made with greater assurance
- Schedules can be established to avoid past difficulties
- Overall risk is reduced
- Nevertheless, a project manager should not become obsessive about estimation
- Plans should be iterative and allow adjustments as time passes and more is made certain

## Tasks List for Project Planning

- 1) Establish project scope
- 2) Determine feasibility
- 3) Define required resources
- a) Determine human resources required
- b) Define reusable software resources
- c) Identify environmental resources
- 4) Estimate cost and effort
- a) Decompose the problem
- b) Develop two or more estimates using different approaches
- c) Reconcile the estimates
- 5) Develop a project schedule
- a) Establish a meaningful task set
- b) Define a task network
- c) Use scheduling tools to develop a timeline chart
- d) Define schedule tracking mechanisms
- 6) Analyse risks

## Scope and Feasibility

## Software Scope

## Software scope describes

- The functions and features that are to be delivered to end users
- The data that are input to and output from the system
- The content that is presented to users as a consequence of using the software
- The performance, constraints, interfaces, and reliability that bound the system

## Scope can be define using two techniques

- A narrative description of software scope is developed after communication with all stakeholders
- A set of use cases is developed by end users

## Software Scope

After the scope has been identified, two questions are asked

- Can we build software to meet this scope?
- Is the project feasible?

Software engineers too often rush past these questions

Later they become mired in a project that is doomed from the onset

## Feasibility

After the scope is resolved, feasibility is addressed

Software feasibility has four dimensions

Technology: Is the project technically feasible? Is it within the state of the art?

Finance: Is is financially feasible? Can development be completed at a cost that the client can afford?

Time: Will the project's time-to-market beat the competition?

Resources: Does the software organization have the resources needed to succeed in doing the project?

## Project Resources

## Determine Resources

Three major categories of software engineering resources

- Human Resources
- Software Resources
- Environmental Resources

Each resource is specified with

- A description of the resource
- A statement of availability
- The time when the resource will be required
- The duration of time that the resource will be applied

## Determine Resources

## People

- Number required
- Skills required
- Geographical location

<!-- image -->

## Software Components

- Off-the-shelf components
- Full-experience components
- Partial-experience components
- New components

## Environmental

- Computer hardware
- Software
- Network resources

## Human Resources

## This estimation involves

- Selecting Skills (required to complete development)
- Specifying organizational positions (manager, senior s/w eng, ..) and specialty
- Determining number of people based on development effort
- For small projects, single person can do all s/w eng tasks
- For large projects, more number of people involved which may be geographically distributed. So, location of resource also specified

## Software Resources

## Off-the-shelf components

- Components are from a third party or were developed for a previous project
- Ready to use; fully validated and documented; virtually no risk

## Full-experience components

- Components are similar to the software that needs to be built
- Software team has full experience in the application area of these components
- Modification of components will incur relatively low risk

## Partial-experience components

- Components are related somehow to the software that needs to be built but will require substantial modification
- Software team has only limited experience in the application area of these components
- Modifications that are required have a fair degree of risk

## New components

- Components must be built from scratch by the software team specifically for the needs of the current project
- Software team has no practical experience in the application area
- Software development of components has a high degree of risk

## Environmental Resources

A Software Engineering Environment (SEE) incorporates hardware, software, and network resources that provide platforms and tools to develop and test software work products.

Most software organizations have many projects that require access to the SEE provided by the organization.

Planners must identify the time window required for hardware and software and verify that these resources will be available

## Project Estimation

## Factors Affecting Project Estimation

The accuracy of a software project estimate is predicated on:

- The degree to which the planner has properly estimated the size (e.g., KLOC) of the product to be built
- The ability to translate the size estimate into human effort, calendar time, and money
- The degree to which the project plan reflects the abilities of the software team
- The stability of both the product requirements and the environment that supports the software engineering effort

## Project Estimation Options

Options for achieving reliable cost and effort estimates

- 1) Base estimates on similar projects that have already been completed
- 2) Use relatively simple decomposition techniques to generate project cost and effort estimates
- 3) Use one or more empirical estimation models for software cost and effort estimation

Option #1 can work reasonably well, but it also relies on other project influences being roughly equivalent

Option #2 and Option #3 can be done in tandem to cross check each other Project Estimation Approaches

## Project Estimation Approaches

## · Decomposition techniques

- These take a "divide and conquer" approach
- Cost and effort estimation are performed in a stepwise fashion by breaking down a project intomajor functions and related software engineering activities

## · Empirical estimationmodels (next lecture)

- Offer a potentially valuable estimation approach if the historical data used to seed the estimate is good

Decomposition Techniques

## Decomposition Techniques

## Introduction

- Before an estimate can be made and decomposition techniques applied, the planner must
- Understand the scope and feasibilty of the software to be built
- Generate an estimate of the software's size
- Then one of two approaches are used
- Problem-based estimation
- Based on project size (either source lines of code or function point) estimates
- Process-based estimation
- Based on the effort (man per month) required to accomplish each task

Software Sizing

## Software Sizing

- Function point sizing
- Develop estimates of the information domain characteristics.
- Standard component sizing
- Estimate the number of occurrences of each standard component
- Use historical project data to determine the delivered LOC size per standard component

The results of these estimates are used to compute an optimistic (low), a most likely, and a pessimistic (high) value for software size Problem-Based Estimation

## Problem-Based Estimation

- 1) Start with a bounded statement of scope
- 2) Decompose the software into problem functions that can each be estimated individually
- 3) Compute a software size (LOC or FP value) for each function
- 4) Combine problem functions sizes to calculate the overall size for the entire project
- 5) Estimate the total project cost (dollars) using (COST per LOC)
- 6) Estimate the total project effort (person-month) using the productivity metric (e.g., LOC per person-month or FP per person-month)

Problem-Based Estimation

## Problem-Based Estimation

- For both approaches, the planner uses lessons learned to estimate an optimistic, most likely, and pessimistic size value for each function or count (for each information domain value)
- Then the expected size value S is computed as follows:

<!-- formula-not-decoded -->

## Problem-Based Estimation

## Example

Suppose a system has 3 components as shown below.

Calculate the total project effort, given productivity = 300 LOC per person-month.

| Component   | Optimistic (O)   | Most Likely (M)   | Pessimistic (P)   |
|-------------|------------------|-------------------|-------------------|
| Login       | 100 LOC          | 150 LOC           | 200 LOC           |
| Payment     | 200 LOC          | 300 LOC           | 500 LOC           |
| Reports     | 150 LOC          | 250 LOC           | 350 LOC           |

## Problem-Based Estimation

Thus:

<!-- formula-not-decoded -->

<!-- formula-not-decoded -->

So, the total project size is approximately 717 LOC.

<!-- formula-not-decoded -->

<!-- formula-not-decoded -->

## Problem-Based Estimation

## Calculate the total effort

Given the team's productivity is 300 LOC per person-month.

The effort is calculated as:

Effort= total loc / productivity

- = 717/ 300= 2.39
- = 3 person-month.

Process-Based Estimation

## Process-Based Estimation

A software estimation technique that breaks a project into functions or development activities.

Estimate the effort required for each function part, then add the estimates to find the total effort.

The total effort can be used to estimate project cost and approximate duration.

## Process-Based Estimation

- 1) Identify the set of functions that the software needs to perform as obtained from the project scope
- 2) Estimate the effort (person-month) that will be required to accomplish for each function
- 3) Compute the total effort estimated for all functions
- 4) Compute the total cost

## Process-Based Estimation: Student Management System

## Student registration

Store and update student records

## Grade management

Record and manage grades

## Report generation

Produce student reports

## Attendance management

Track student attendance

## User authentication

Control access to the system

## Estimate Effort for Each Function

| Software function     | Estimated effort   |
|-----------------------|--------------------|
| Student registration  | 8                  |
| Grade management      | 10                 |
| Attendance management | 7                  |
| Report generation     | 5                  |
| User authentication   | 4                  |
| TOTAL                 | 34 person-month    |

## Calculate Total Effort

Add the estimated effort for all five functions:

8 + 10 + 7 + 5 + 4 = 34 person-month

Result

Total estimated effort = 34 person-month

## Estimate Development Cost

Assumption: one person-month costs $1000.

Formula: Total cost = Total effort ×Cost per person-month

34 × $1000 = $34, 000

Estimated development cost: $34,000 (based on the stated rate).

## Thank you