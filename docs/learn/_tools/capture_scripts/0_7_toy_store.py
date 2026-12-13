# Toy example (not our code): a store that refuses to answer for a moment it has moved past.
# The books' own script for chapter 0.7. Plain Python, nothing imported, nothing written.


class ToyStore:
    def __init__(self):
        self.writes = []  # (moment, fact): the moment each fact became true

    def write(self, moment, fact):
        self.writes.append((moment, fact))

    def view(self, as_of):
        if any(moment >= as_of for moment, _ in self.writes):
            raise ValueError(f"refused: I already hold a write at or after {as_of}")
        return [fact for _, fact in self.writes]  # all of them are from before as_of


store = ToyStore()
store.write(900, "C0101 registered the biller citypower")
print("view(1000):", store.view(1000))
store.write(1030, "a visit ended: C0101 made one more session")
for moment in (1000, 1030, 1031):
    try:
        print(f"view({moment}):", store.view(moment))
    except ValueError as error:
        print(f"view({moment}):", error)
