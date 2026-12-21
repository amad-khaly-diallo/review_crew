def test_list_courts_filtered_by_sport(client, courts):
    response = client.get("/courts", params={"sport": "badminton"})
    assert response.status_code == 200
    listed_courts = response.json()
    assert len(listed_courts) == 2
    for court in listed_courts:
        assert court["sport"] == "badminton"

