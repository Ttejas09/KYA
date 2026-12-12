# Toy example (not our code): join each volunteer to the customers they used, then deal the groups.
visits = [("P1", "C1"), ("P2", "C1"), ("P3", "C2"), ("P2", "C3"), ("P4", "C4"), ("P5", "C4")]
parent = {}


def root(node):  # follow the links up to the group's first member
    parent.setdefault(node, node)
    while parent[node] != node:
        node = parent[node]
    return node


for person, customer in visits:  # a visit joins its person's group to its customer's group
    a, b = root(person), root(customer)
    parent[max(a, b)] = min(a, b)

sizes = {}
for _, customer in visits:
    sizes[root(customer)] = sizes.get(root(customer), 0) + 1  # visits per group

shares = {"train": 0.6, "validation": 0.2, "test": 0.2}
filled = dict.fromkeys(shares, 0)
for group in sorted(sizes, key=lambda g: -sizes[g]):  # largest group first
    split = max(shares, key=lambda s: shares[s] * len(visits) - filled[s])  # furthest below share
    filled[split] += sizes[group]
    members = sorted(n for n in parent if root(n) == group)
    print(f"{split:10} {sizes[group]} visits  {members}")
