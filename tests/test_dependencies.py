import networkx as nx


def test_networkx_shortest_path():
    graph = nx.path_graph(["h1", "s1", "h2"])
    assert nx.shortest_path(graph, "h1", "h2") == ["h1", "s1", "h2"]


def test_os_ken_openflow13_import():
    from os_ken.ofproto import ofproto_v1_3

    assert ofproto_v1_3.OFP_VERSION == 0x04

