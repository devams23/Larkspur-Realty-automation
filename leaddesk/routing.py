"""Routing (house_rules 3a). Leads must be passed in arrival order: the cap is counted in that order."""


def on_leave(agent, day):
    if day is None or agent["leave_from"] is None:
        return False
    return agent["leave_from"] <= day <= (agent["leave_to"] or agent["leave_from"])


def route(leads, config, ref):
    cap = config["routing"]["max_new_leads_per_agent"]
    agents = ref["agents"]                                   # sorted by agent id
    taken = {a["agent_id"]: 0 for a in agents}
    by_id = {a["agent_id"]: a for a in agents}
    lead_by_id = {l["lead_id"]: l for l in leads}

    for lead in leads:
        lead["assigned_agent_id"] = None
        day = lead["_received_dt"].date() if lead["_received_dt"] else None

        if lead["opt_out"]:
            continue

        if lead["duplicate_of"]:
            # Same agent as the original; a duplicate is not a new lead, so it is not counted.
            agent_id = lead_by_id[lead["duplicate_of"]]["assigned_agent_id"]
            lead["assigned_agent_id"] = agent_id
            if agent_id and on_leave(by_id[agent_id], day):
                lead["review_reasons"].append(
                    f"duplicate of {lead['duplicate_of']}, but its agent {agent_id} is on leave on {day}")
            continue

        if not lead["localities"]:
            continue

        first = lead["localities"][0]
        for agent in agents:
            if first in agent["territory"] and not on_leave(agent, day) and taken[agent["agent_id"]] < cap:
                lead["assigned_agent_id"] = agent["agent_id"]
                taken[agent["agent_id"]] += 1
                break
        else:
            lead["review_reasons"].append(f"no agent free for {first} (on leave or at the {cap}-lead cap)")
    return taken
