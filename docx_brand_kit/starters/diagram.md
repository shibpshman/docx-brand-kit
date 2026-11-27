---
title: How a request is handled
landscape: yes
Document: DESK-01
Revision: 1
Owner: Coordinators
---
<!-- A starter diagram page. In a flow block each line is "Lane: what happens"; the diagram draws the
lanes in the order they first appear and numbers the steps in order. -->

```flow
records: Request log
Visitor: Asks for help at the front table.
Volunteer: Listens, and writes the request in the log.
Request log: The request gets a number and a date.
Coordinator: Picks it up within two days and contacts the visitor.
Request log: The outcome is written next to the request.
```

## Out of the ordinary

- **If the request is urgent**, the volunteer calls the coordinator straight away.
- **If nobody can help with it**, the coordinator tells the visitor where else to ask.
