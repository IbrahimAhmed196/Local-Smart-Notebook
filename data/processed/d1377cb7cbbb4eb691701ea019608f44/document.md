## Software Project Management

LECTURE 6

DR.DINA FAWZY

## Software project planning activities

- ◼ Software project planning includes five major activities:
-  Estimation (of cost, time,..)
-  Scheduling
-  Risk Analysis
-  Quality Management
-  Change Management

## Project Estimation

## What is Project Estimation?

Project estimation involves predicting the time, cost, and resources required to complete a project successfully.

Accurate estimates allow managers to make realistic plans, negotiate deadlines, and allocate budgets effectively.

Project estimation includes:

Time estimation: How long tasks will take

Cost estimation: Total project expenses

Resource estimation: Human, equipment, and material needs

## Project Estimation

## Benefits of Accurate Project Estimation

Accurate estimation benefits managers and teams by:

1. Reducing the risk of project overruns
2. Setting achievable deadlines
3. Improving client satisfaction
4. Enhancing team productivity
5. Providing a basis for performance evaluation

## Project Time Estimate and Scheduling

Effective project time estimation and scheduling are crucial for managers to ensure timely delivery and optimal resource utilization.

## Project Time Estimation

Software development time estimation forecasts how long it will take to design, build, test, and deliver a software product.

Time estimation is based on:

Project complexity: architecture, integrations, security

Requirements clarity: vague or changing requirements cause major delays.

Team experience and size: senior engineers reduce risk and rework.

Technical unknowns: require trainings.

## Project Scheduling

## What is Project Scheduling?

Project scheduling is the process of planning, organizing, and sequencing project tasks to ensure timely completion.

It provides a roadmap that identifies what needs to be done, when it should be done, and who is responsible.

Accurate scheduling helps managers allocate resources efficiently, minimize risks, and track progress against deadlines.

## Project Scheduling

## Project scheduling is a core management function because it:

Ensures projects are completed on time

Helps prioritize critical tasks

Improves resource allocation and workload balancing

Provides visibility into potential bottlenecks

Without proper scheduling, projects are subject to delays, cost overruns, and missed objectives.

## Time Estimation vs Scheduling

| Aspect        | Time Estimation                             | Scheduling                                        |
|---------------|---------------------------------------------|---------------------------------------------------|
| Main Question | How long will it take?                      | When will it be done?                             |
| Focus         | Duration and effort                         | Timeline and dependencies                         |
| Input         | Task complexity, resources, historical data | Estimated durations and dependencies              |
| Techniques    | Expert judgment, PERT, analogy              | Gantt charts, CPM, PERT networks                  |
| Output        | Estimated effort and duration               | Project timetable                                 |
| Example       | Coding requires 10 working days             | Coding starts November 1 and finishes November 14 |

## Example on Time Estimation

| Activity              | Estimated Duration   |
|-----------------------|----------------------|
| Requirements Analysis | 5 days               |
| System Design         | 4 days               |
| Coding                | 10 days              |
| Testing               | 5 days               |
| Deployment            | 2 days               |
| Total                 | 26 working days      |

## Example on Project Scheduling

<!-- image -->

## Project Time Management Processes

## Work Breakdown Structure (WBS)

Identify project activities

<!-- image -->

↓

Time Estimation

Estimate effort and duration

<!-- image -->

↓

Project Scheduling

Define sequence, dependencies and dates

<!-- image -->

↓

Schedule Baseline

Approved timeline used to monitor progress

## Project Time Estimation

The software equation, suggested by Putnam &amp; Myers

A parametric estimation technique assumes a specific distribution of effort over life of software project

<!-- formula-not-decoded -->

- E = effort in person-months or person-years
- B = special skills factor
- P = productivity factor
- t = project duration

## Project Time Estimation

## Values of B

| Software size (KLOC)   |   (B) value |
|------------------------|-------------|
| 5-15                   |        0.16 |
| 20                     |        0.18 |
| 30                     |        0.28 |
| 40                     |        0.34 |
| 50                     |        0.37 |
| More than 70           |        0.39 |

## Estimate The Duration

Start with:

<!-- formula-not-decoded -->

Duration (t) is:

<!-- formula-not-decoded -->

## Example

Estimate the project duration in months using the following parameters

| Parameter                  | Value          |
|----------------------------|----------------|
| Software size (LOC)        | 50,000         |
| Special skills factor (B)  | 0.37           |
| Productivity parameter (P) | 10,000         |
| Effort (E)                 | 8 person-years |
| Duration (t)               | Unknown        |

## Example

## Substitute the values

<!-- formula-not-decoded -->

t= 1.55 years

t= 1.55 * 12

= 18.6 Months

<!-- formula-not-decoded -->

## PERT - Program Evaluation and Review Technique

A three points estimation technique.

Consider three scenarios for each task: optimistic, pessimistic, and most likely.

PERT uses three time estimates:

- a = Optimistic time: best-case duration
- m = Most likely time: normal expected duration
- b = Pessimistic time: worst-case duration

| Activity   |   Optimistic (a) |   Most Likely (m) |   Pessimistic (b) |
|------------|------------------|-------------------|-------------------|
| A          |                2 |                 4 |                 6 |
| B          |                3 |                 5 |                 7 |
| C          |                2 |                 3 |                 4 |
| D          |                4 |                 6 |                 8 |

## PERT - Program Evaluation and Review Technique

Calculate the expected duration using the formula:

<!-- formula-not-decoded -->

| Activity   | Calculation       |   Estimated Time |
|------------|-------------------|------------------|
| A          | (2 + 4×4 + 6) / 6 |             4.00 |
| B          | (3 + 4×5 + 7) / 6 |             5.00 |
| C          | (2 + 4×3 + 4) / 6 |             3.00 |
| D          | (4 + 4×6 + 8) / 6 |             6.00 |

## Project Scheduling Steps

## 1. Define Project Scope

Clearly outline the project objectives, deliverables, and constraints.

A well-defined scope helps prevent scope creep, which can impact schedules.

## 2. Identify Tasks

Break down the project into smaller, manageable tasks.

Each task should be specific, measurable, and achievable.

## Project Scheduling Steps

## 3. Determine Task Dependencies

Identify which tasks must be completed before others can start. Use dependency types such as:

Finish-to-Start (FS)

Start-to-Start (SS)

Finish-to-Finish (FF)

Start-to-Finish (SF)

## Project Scheduling Steps

## 4. Estimate Task Durations

Apply the appropriate estimation technique to predict how long each task will take.

## 5. Allocate Resources

Assign team members, equipment, and software materials to tasks.

Consider availability and skill levels to avoid resource conflicts.

## Project Scheduling Steps

## 6. Develop the Schedule

Create a timeline using tools like Gantt charts or project management software.

Include milestones to track key achievements.

## 7. Monitor and Control

Regularly track progress against the baseline schedule and adjust for delays, resource shortages, or changes in project scope.

## Project Scheduling Challenges

Inaccurate data

Changing project requirements

Resource availability issues

Dependencies and delays

Managers should proactively address these challenges through regular reviews and risk assessments.

## Reference- Project Scheduling Tools

Microsoft Project

Primavera

Asana

Trello

Jira

Smartsheet Thank you