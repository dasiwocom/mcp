import pytest

from proteus_mcp.netlist import parse


def test_sdf_reads_power_members_and_quoted_commas():
    netlist = parse('''*PARTLIST,2
U1,"MICRO","Board, custom",PINSWAP="1,2",PROGRAM=board.hex
R1,RES,10k
*NETLIST,2
VCC,3,CLASS=POWER
VCC,PR
U1,PP,VCC
R1,PS,1
OUT,1
U1,IO,$OUT$
''')
    assert netlist.parts["U1"].value == '"Board, custom"'
    assert netlist.parts["U1"].properties == {"PINSWAP": '"1,2"', "PROGRAM": "board.hex"}
    assert netlist.power == {"VCC"}
    assert netlist.nets["VCC"] == [("U1", "VCC"), ("R1", "1")]
    assert netlist.net_of("u1", "out") == "OUT"
    assert "OUT" not in netlist.summary()["nets"]


def test_truncated_member_list_raises():
    with pytest.raises(ValueError, match="Unexpected end of net N"):
        parse("*PARTLIST,1\nR1,RES,10k\n*NETLIST,1\nN,2\nR1,PS,1\n")
