## Round PR2483: Agents get told about a wrong argument name (2027-01-01)

**U2483 A connected agent that sends a wrong argument name to any tool gets a refusal that lists the right names.** As a game master, I want my agent to be told when it misspells an argument, so that a proposal never loses a value without a warning. *(agent_access)*

- A write tool with an unknown argument is refused and files no proposal.
- A read tool with an unknown argument is refused with the same kind of message.
- A call with only known arguments still works.
- A feature-off refusal comes before the unknown argument message.
